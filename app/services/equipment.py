"""Equipamentos, vínculo explícito de histórico e manutenção sem envio externo."""
from datetime import date, timedelta

from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Cliente, Equipamento, OrdemServico, registrar
from app.utils.sanitizers import sanitize_text


def positive_integer(value, maximum=2147483647):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Informe um identificador ou intervalo inteiro válido.")
    text = str(value).strip()
    if not text.isascii() or not text.isdecimal() or not 1 <= int(text) <= maximum:
        raise ValueError("Informe um identificador ou intervalo inteiro válido.")
    return int(text)


def equipment_for_order(organization_id, cliente_id, equipment_id):
    equipment = Equipamento.query.filter_by(id=positive_integer(equipment_id),
        organization_id=organization_id, cliente_id=positive_integer(cliente_id), ativo=True).first()
    if not equipment:
        raise ValueError("Equipamento ativo não encontrado para este cliente.")
    return equipment


def save_equipment(organization_id, data, equipment=None):
    customer_id = equipment.cliente_id if equipment else positive_integer(data.get("cliente_id"))
    customer = Cliente.query.filter_by(id=customer_id, organization_id=organization_id).first()
    if not customer or (equipment is None and not customer.ativo):
        raise ValueError("Cliente ativo não encontrado.")
    category = sanitize_text(data.get("tipo_aparelho"), max_length=100)
    if not category:
        raise ValueError("Informe o tipo do equipamento.")
    interval = data.get("intervalo_manutencao_dias")
    interval = positive_integer(interval, 3650) if interval not in (None, "") else None
    raw_date = data.get("proxima_manutencao")
    try:
        next_date = date.fromisoformat(str(raw_date)) if raw_date else None
    except ValueError:
        raise ValueError("Data de manutenção inválida.") from None
    if next_date and interval and next_date > date.max - timedelta(days=interval):
        raise ValueError("Data de manutenção fora do intervalo suportado.")
    creating = equipment is None
    if creating:
        equipment = Equipamento(organization_id=organization_id, cliente_id=customer.id)
    equipment.tipo_aparelho = category
    for field in ("marca", "modelo", "numero_serie"):
        setattr(equipment, field, sanitize_text(data.get(field), max_length=100) or None)
    equipment.intervalo_manutencao_dias = interval
    equipment.proxima_manutencao = next_date
    db.session.add(equipment)
    db.session.flush()
    registrar("criacao" if creating else "edicao", "equipamentos", f"Equipamento id={equipment.id}",
        f"cliente_id={customer.id}", organization_id=organization_id)
    return equipment


def link_order(equipment, order_id):
    order = OrdemServico.query.join(Cliente).filter(
        OrdemServico.id == positive_integer(order_id),
        OrdemServico.organization_id == equipment.organization_id,
        OrdemServico.cliente_id == equipment.cliente_id,
        Cliente.organization_id == equipment.organization_id,
        Cliente.ativo.is_(True), OrdemServico.deletado_em.is_(None)).first()
    if not equipment.ativo or not order:
        raise ValueError("OS não encontrada para este equipamento e cliente ativo no cadastro.")
    if order.equipamento_id not in (None, equipment.id):
        raise ValueError("Esta OS já está vinculada a outro equipamento.")
    if order.equipamento_id is None:
        changed = OrdemServico.query.filter_by(id=order.id, organization_id=equipment.organization_id,
            equipamento_id=None).update({"equipamento_id": equipment.id})
        if not changed:
            raise ValueError("A OS foi vinculada por outra operação. Atualize a página.")
        registrar("edicao", "equipamentos", f"Vínculo equipamento_id={equipment.id} os_id={order.id}",
            organization_id=equipment.organization_id)
    return order


def complete_maintenance(equipment, today=None):
    today = today or date.today()
    if not equipment.ativo or equipment.proxima_manutencao is None or equipment.proxima_manutencao > today:
        raise ValueError("Não há manutenção vencida ou prevista para hoje neste equipamento ativo.")
    interval = equipment.intervalo_manutencao_dias
    if interval and today > date.max - timedelta(days=interval):
        raise ValueError("Próxima manutenção fora do intervalo suportado.")
    next_date = today + timedelta(days=interval) if interval else None
    changed = Equipamento.query.filter_by(id=equipment.id, organization_id=equipment.organization_id,
        ativo=True, proxima_manutencao=equipment.proxima_manutencao).update({
        "ultima_manutencao": today, "proxima_manutencao": next_date,
    })
    if not changed:
        raise ValueError("Esta manutenção já foi alterada. Atualize a página.")
    db.session.refresh(equipment)
    registrar("edicao", "equipamentos", f"Manutenção concluída equipamento_id={equipment.id}",
        organization_id=equipment.organization_id)


def maintenance_due(organization_id, today=None):
    return Equipamento.query.options(joinedload(Equipamento.cliente)).join(Cliente).filter(
        Equipamento.organization_id == organization_id,
        Cliente.organization_id == organization_id,
        Cliente.ativo.is_(True), Equipamento.ativo.is_(True),
        Equipamento.proxima_manutencao <= (today or date.today()),
    ).order_by(Equipamento.proxima_manutencao, Equipamento.id)
