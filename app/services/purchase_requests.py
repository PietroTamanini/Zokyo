"""Transições transacionais de solicitações de compra e recebimento no estoque."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.models import Fornecedor, Peca, PurchaseRequest, PurchaseRequestLine
from app.services.inventory import receive_lot

_MAX_QUANTITY = 2_147_483_647
_MAX_UNIT_COST = Decimal("9999999.99")


def _positive_integer(value, label):
    if isinstance(value, bool):
        raise ValueError(f"{label} deve ser um número inteiro positivo.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} deve ser um número inteiro positivo.") from exc
    if str(value).strip() not in {str(parsed), f"+{parsed}"} or parsed <= 0 or parsed > _MAX_QUANTITY:
        raise ValueError(f"{label} deve ser um número inteiro positivo dentro do limite.")
    return parsed


def _unit_cost(value):
    try:
        cost = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Custo unitário inválido.") from exc
    if not cost.is_finite() or cost < 0 or cost > _MAX_UNIT_COST or cost.as_tuple().exponent < -2:
        raise ValueError("Custo unitário deve ser finito, não negativo e ter no máximo duas casas decimais.")
    return cost


def create_purchase_request(organization_id, user_id, supplier_id, part_id, quantity, unit_cost, notes=None):
    """Cria pedido unitário em estado requested, sem alterar saldo do estoque."""
    supplier_id = _positive_integer(supplier_id, "Fornecedor")
    part_id = _positive_integer(part_id, "Peça")
    quantity = _positive_integer(quantity, "Quantidade")
    cost = _unit_cost(unit_cost)
    supplier = Fornecedor.query.filter_by(
        id=supplier_id, organization_id=organization_id, ativo=True,
    ).first()
    if not supplier:
        raise ValueError("Fornecedor inválido para esta empresa.")
    part = Peca.query.filter_by(
        id=part_id, organization_id=organization_id, ativo=True,
    ).filter(Peca.deletado_em.is_(None)).with_for_update().first()
    if not part:
        raise ValueError("Peça inválida para esta empresa.")
    request = PurchaseRequest(
        organization_id=organization_id, supplier_id=supplier.id, requested_by_id=user_id,
        status="requested", notes=notes,
    )
    db.session.add(request)
    db.session.flush()
    line = PurchaseRequestLine(
        request_id=request.id, organization_id=organization_id, part_id=part.id,
        quantity=quantity, unit_cost=cost,
    )
    db.session.add(line)
    db.session.flush()
    return request


def decide_purchase_request(request_id, organization_id, user_id, approved):
    """Aprova ou recusa uma solicitação ainda pendente."""
    purchase = (
        PurchaseRequest.query.filter_by(id=request_id, organization_id=organization_id)
        .with_for_update().first()
    )
    if not purchase:
        raise LookupError("Solicitação de compra não encontrada.")
    if purchase.status != "requested":
        raise ValueError("Somente solicitações pendentes podem receber decisão.")
    purchase.status = "approved" if approved else "rejected"
    purchase.decided_by_id = user_id
    purchase.decided_at = datetime.now(timezone.utc)
    return purchase


def receive_purchase_request(request_id, organization_id, user_id):
    """Recebe todas as linhas aprovadas como lotes e atualiza o estoque atomicamente."""
    purchase = (
        PurchaseRequest.query.filter_by(id=request_id, organization_id=organization_id)
        .with_for_update().first()
    )
    if not purchase:
        raise LookupError("Solicitação de compra não encontrada.")
    if purchase.status != "approved":
        raise ValueError("Somente pedidos aprovados podem ser recebidos.")
    if not purchase.lines:
        raise ValueError("Solicitação sem itens não pode ser recebida.")
    supplier = Fornecedor.query.filter_by(id=purchase.supplier_id, organization_id=organization_id).first()
    if not supplier:
        raise ValueError("Fornecedor da solicitação não pertence a esta empresa.")

    received = []
    for line in purchase.lines:
        if line.received_lot_id:
            raise ValueError("Um item deste pedido já foi recebido.")
        part = (
            Peca.query.filter_by(id=line.part_id, organization_id=organization_id, ativo=True)
            .filter(Peca.deletado_em.is_(None)).with_for_update().first()
        )
        if not part:
            raise ValueError("Uma peça do pedido não está mais ativa nesta empresa.")
        lot = receive_lot(
            part, user_id, f"COMPRA-{purchase.id}-{line.id}", line.quantity,
            float(line.unit_cost), f"Recebimento pedido #{purchase.id}", supplier_id=supplier.id,
        )
        line.received_lot_id = lot.id
        received.append(lot)

    purchase.status = "received"
    purchase.received_by_id = user_id
    purchase.received_at = datetime.now(timezone.utc)
    return purchase, received
