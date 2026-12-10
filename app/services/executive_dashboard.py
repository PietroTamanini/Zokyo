"""Indicadores executivos com escopo explícito e períodos semiabertos."""
from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import contains_eager, load_only

from app.extensions import db
from app.models import InventoryLot, OrdemServico, OSPartAvulsa, Peca, Transacao, os_pecas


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
        "stalled_count": stalled.order_by(None).count(),
        "stalled_orders": stalled.limit(5).all(),
        "critical_count": critical.order_by(None).count(),
        "critical_parts": critical.limit(5).all(),
    }


def executive_financial_summary(organization_id: int, start: datetime, end: datetime, now: datetime) -> dict:
    """Margem projetada das OS abertas no período e dívida vencida atual."""
    period_filters = (
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.status != "cancelado",
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
    )
    order_ids = select(OrdemServico.id).where(*period_filters)
    costs = select(
        os_pecas.c.os_id,
        func.sum(os_pecas.c.quantidade * func.coalesce(os_pecas.c.custo_unitario, Peca.custo, 0)).label("total"),
    ).select_from(os_pecas.join(Peca, os_pecas.c.peca_id == Peca.id)).where(
        Peca.organization_id == organization_id, os_pecas.c.os_id.in_(order_ids),
    ).group_by(os_pecas.c.os_id).subquery()
    custom_costs = None
    if db.inspect(db.engine).has_table("os_pecas_avulsas"):
        custom_costs = select(
            OSPartAvulsa.os_id,
            func.sum(OSPartAvulsa.quantidade * OSPartAvulsa.valor_unitario).label("total"),
        ).join(OrdemServico, OrdemServico.id == OSPartAvulsa.os_id).where(
            OrdemServico.organization_id == organization_id, OSPartAvulsa.os_id.in_(order_ids),
        ).group_by(OSPartAvulsa.os_id).subquery()
    commissions = select(
        Transacao.os_id, func.sum(Transacao.comissao_valor).label("total"),
    ).where(
        Transacao.organization_id == organization_id, Transacao.os_id.in_(order_ids),
        Transacao.tipo == "receita", Transacao.status == "pago",
    ).group_by(Transacao.os_id).subquery()
    part_cost = func.coalesce(costs.c.total, 0)
    if custom_costs is not None:
        part_cost += func.coalesce(custom_costs.c.total, 0)
    rows = db.session.query(OrdemServico, part_cost, commissions.c.total).options(load_only(
        OrdemServico.valor_servico, OrdemServico.valor_pecas, OrdemServico.desconto,
        OrdemServico.horas_trabalho, OrdemServico.custo_hora,
    )).outerjoin(costs, costs.c.os_id == OrdemServico.id)
    if custom_costs is not None:
        rows = rows.outerjoin(custom_costs, custom_costs.c.os_id == OrdemServico.id)
    rows = rows.outerjoin(
        commissions, commissions.c.os_id == OrdemServico.id,
    ).filter(*period_filters).yield_per(128)
    billed_cents = profit_cents = order_count = 0
    for order, cost, commission in rows:
        total = order.valor_total
        order_profit = round(total - round(float(cost or 0), 2) - order.custo_mao_obra - float(commission or 0), 2)
        billed_cents += round(total * 100)
        profit_cents += round(order_profit * 100)
        order_count += 1
    billed = billed_cents / 100
    profit = profit_cents / 100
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
        "order_count": order_count,
    }


def stock_expiry(organization_id: int, now: datetime) -> dict:
    """Lotes com saldo vencidos ou com vencimento nos próximos 30 dias."""
    now = now.replace(tzinfo=None)
    query = InventoryLot.query.join(Peca).filter(
        InventoryLot.organization_id == organization_id,
        Peca.organization_id == organization_id,
        Peca.ativo.is_(True), Peca.deletado_em.is_(None),
        InventoryLot.active.is_(True), InventoryLot.quantity > 0,
        InventoryLot.expires_at <= now + timedelta(days=30),
    )
    expired, expiring = query.with_entities(
        func.count(case((InventoryLot.expires_at <= now, 1))),
        func.count(case((InventoryLot.expires_at > now, 1))),
    ).one()
    lots = query.options(contains_eager(InventoryLot.part)).order_by(
        InventoryLot.expires_at, InventoryLot.id,
    ).limit(10).all() if expired or expiring else []
    return {"expired": expired, "expiring": expiring, "lots": lots}
