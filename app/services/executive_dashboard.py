"""Indicadores executivos com escopo explícito e períodos semiabertos."""
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import InventoryLot, OrdemServico, Peca, Transacao
from app.services.financial_analytics import _financial_rows_for_orders, _normalized_now


def operational_priorities(organization_id: int, now: datetime) -> dict:
    """Ordens abertas sem atualização há sete dias e peças ativas no mínimo."""
    cutoff = now.replace(tzinfo=None) - timedelta(days=7)
    stalled = OrdemServico.query.filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.baixada_em.is_(None),
        OrdemServico.status.notin_(["entregue", "cancelado"]),
        func.coalesce(OrdemServico.atualizado_em, OrdemServico.data_entrada) <= cutoff,
    ).order_by(func.coalesce(OrdemServico.atualizado_em, OrdemServico.data_entrada), OrdemServico.id)
    critical = Peca.query.filter(
        Peca.organization_id == organization_id,
        Peca.ativo.is_(True),
        Peca.deletado_em.is_(None),
        Peca.quantidade <= Peca.estoque_minimo,
    ).order_by(Peca.quantidade, Peca.id)
    return {
        "stalled_count": stalled.count(),
        "stalled_orders": stalled.limit(5).all(),
        "critical_count": critical.count(),
        "critical_parts": critical.limit(5).all(),
    }


def executive_financial_summary(organization_id: int, start: datetime, end: datetime, now: datetime) -> dict:
    """Margem projetada das OS abertas no período e dívida vencida atual."""
    orders = OrdemServico.query.options(joinedload(OrdemServico.cliente)).filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.status != "cancelado",
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
    ).all()
    rows = _financial_rows_for_orders(orders, _normalized_now(now))
    billed = round(sum(row["total"] for row in rows), 2)
    profit = round(sum(row["profit"] for row in rows), 2)
    overdue = db.session.query(func.coalesce(func.sum(Transacao.valor), 0)).outerjoin(
        OrdemServico, OrdemServico.id == Transacao.os_id,
    ).filter(
        Transacao.organization_id == organization_id,
        Transacao.tipo == "receita",
        Transacao.status == "pendente",
        Transacao.data_vencimento < now.replace(tzinfo=None),
        db.or_(Transacao.os_id.is_(None), db.and_(
            OrdemServico.organization_id == organization_id,
            OrdemServico.deletado_em.is_(None),
            OrdemServico.status != "cancelado",
        )),
    ).scalar()
    return {
        "billed": billed,
        "projected_profit": profit,
        "projected_margin": round(profit / billed * 100, 2) if billed > 0 else 0,
        "overdue": float(overdue),
        "order_count": len(rows),
    }


def stock_expiry(organization_id: int, now: datetime) -> dict:
    """Lotes com saldo vencidos ou com vencimento nos próximos 30 dias."""
    now = now.replace(tzinfo=None)
    query = InventoryLot.query.options(joinedload(InventoryLot.part)).join(Peca).filter(
        InventoryLot.organization_id == organization_id,
        Peca.organization_id == organization_id,
        Peca.ativo.is_(True), Peca.deletado_em.is_(None),
        InventoryLot.active.is_(True), InventoryLot.quantity > 0,
        InventoryLot.expires_at <= now + timedelta(days=30),
    )
    return {
        "expired": query.filter(InventoryLot.expires_at <= now).count(),
        "expiring": query.filter(InventoryLot.expires_at > now).count(),
        "lots": query.order_by(InventoryLot.expires_at, InventoryLot.id).limit(10).all(),
    }
