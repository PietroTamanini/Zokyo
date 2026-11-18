"""Consulta os preços unitários da última entrada por peça e fornecedor."""
from sqlalchemy import func

from app.extensions import db
from app.models import Fornecedor, InventoryLot, Peca


def latest_supplier_prices(organization_id, search="", page=1, per_page=50):
    """Retorna a última entrada registrada de cada combinação peça/fornecedor."""
    latest_ids = (
        db.session.query(
            InventoryLot.id.label("lot_id"),
            func.row_number().over(
                partition_by=(InventoryLot.part_id, InventoryLot.supplier_id),
                order_by=(InventoryLot.received_at.desc(), InventoryLot.id.desc()),
            ).label("position"),
        )
        .join(Peca, Peca.id == InventoryLot.part_id)
        .join(Fornecedor, Fornecedor.id == InventoryLot.supplier_id)
        .filter(
            InventoryLot.organization_id == organization_id,
            InventoryLot.supplier_id.is_not(None),
            Peca.organization_id == organization_id,
            Peca.deletado_em.is_(None),
            Fornecedor.organization_id == organization_id,
        )
        .subquery()
    )
    query = (
        db.session.query(InventoryLot, Peca, Fornecedor)
        .join(latest_ids, latest_ids.c.lot_id == InventoryLot.id)
        .join(Peca, Peca.id == InventoryLot.part_id)
        .join(Fornecedor, Fornecedor.id == InventoryLot.supplier_id)
        .filter(latest_ids.c.position == 1)
    )
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(db.or_(Peca.nome.ilike(pattern), Peca.codigo.ilike(pattern), Fornecedor.nome.ilike(pattern)))

    total = query.order_by(None).count()
    rows = (
        query.order_by(Peca.nome, InventoryLot.unit_cost, Fornecedor.nome, InventoryLot.id)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return total, rows
