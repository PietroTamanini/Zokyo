"""Estimated profitability ranking from explicitly recorded service line items."""
from collections import defaultdict

from sqlalchemy import func

from app.extensions import db
from app.models import OrdemServico, ServiceExecution
from app.services.financial_analytics import _financial_rows_for_orders, _normalized_now


def rank_service_profitability(organization_id, start, end, limit=100):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("O limite deve ser um inteiro entre 1 e 500.")
    orders = OrdemServico.query.filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.status != "cancelado",
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
    ).order_by(OrdemServico.id).all()
    if not orders:
        return []

    by_id = {order.id: order for order in orders}
    financial = {
        row["order"].id: row
        for row in _financial_rows_for_orders(orders, _normalized_now())
    }
    line_rows = db.session.query(
        ServiceExecution.order_id,
        ServiceExecution.catalog_service_id,
        ServiceExecution.service_name,
        func.sum(ServiceExecution.quantity).label("quantity"),
        func.sum(ServiceExecution.unit_price * ServiceExecution.quantity).label("revenue"),
    ).filter(
        ServiceExecution.organization_id == organization_id,
        ServiceExecution.order_id.in_(by_id),
    ).group_by(
        ServiceExecution.order_id,
        ServiceExecution.catalog_service_id,
        ServiceExecution.service_name,
    ).order_by(ServiceExecution.service_name, ServiceExecution.order_id).all()

    billed_by_order = defaultdict(float)
    for row in line_rows:
        billed_by_order[row.order_id] += float(row.revenue or 0)

    totals = {}
    for row in line_rows:
        order = by_id[row.order_id]
        finance = financial[row.order_id]
        line_revenue = float(row.revenue or 0)
        gross_order_revenue = max(
            float(order.valor_total or 0) + float(order.desconto or 0),
            billed_by_order[row.order_id],
        )
        share = line_revenue / gross_order_revenue if gross_order_revenue > 0 else 0
        allocated_cost = (
            finance["part_cost"] + finance["labor_cost"] + finance["commissions"]
            + float(order.desconto or 0)
        ) * share
        key = (
            ("catalog", row.catalog_service_id)
            if row.catalog_service_id is not None
            else ("manual", row.service_name.strip().casefold())
        )
        entry = totals.setdefault(key, {
            "servico_id": row.catalog_service_id,
            "nome": row.service_name,
            "quantidade": 0,
            "ordens": set(),
            "faturamento": 0.0,
            "custo_rateado": 0.0,
        })
        entry["quantidade"] += int(row.quantity or 0)
        entry["ordens"].add(row.order_id)
        entry["faturamento"] += line_revenue
        entry["custo_rateado"] += allocated_cost

    result = []
    for entry in totals.values():
        revenue = round(entry["faturamento"], 2)
        cost = round(entry["custo_rateado"], 2)
        profit = round(revenue - cost, 2)
        result.append({
            **entry,
            "ordens": len(entry["ordens"]),
            "faturamento": revenue,
            "custo_rateado": cost,
            "lucro_estimado": profit,
            "margem_percentual": round(profit / revenue * 100, 2) if revenue > 0 else 0,
        })
    return sorted(result, key=lambda item: (-item["lucro_estimado"], item["nome"].casefold(), item["servico_id"] or 0))[:limit]
