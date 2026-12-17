"""Indicadores financeiros acionaveis por ordem de servico."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, text
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import OrdemServico, OSPartAvulsa, Peca, Transacao
from app.models.ordem_servico import os_pecas


def _normalized_now(value: datetime | None = None) -> datetime:
    value = value or datetime.now(timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _period_date_range(period: str, now: datetime | None = None) -> tuple[datetime, datetime]:
    """Retorna (start, end) para os periodos: 'hoje', 'this_month', 'last_month', 'this_quarter', 'last_quarter', 'this_year', 'last_year'."""
    from datetime import timedelta

    today = (now or _normalized_now()).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    if period == "hoje":
        return today, today + timedelta(days=1)
    if period in {"this_year", "last_year"}:
        year = today.year - (period == "last_year")
        return datetime(year, 1, 1), datetime(year + 1, 1, 1)

    span = 3 if period in {"this_quarter", "last_quarter"} else 1
    month = (today.month - 1) // 3 * 3 + 1 if span == 3 else today.month
    index = today.year * 12 + month - 1
    if period in {"last_month", "last_quarter"}:
        index -= span
    start_year, start_month = divmod(index, 12)
    end_year, end_month = divmod(index + span, 12)
    return datetime(start_year, start_month + 1, 1), datetime(end_year, end_month + 1, 1)


def average_attendance_time(orders: list[OrdemServico], now: datetime | None = None) -> dict:
    """Calcula o tempo médio de atendimento (em dias) entre entrada e saida/pronto."""
    now = now or _normalized_now()
    valid = [o for o in orders if o.data_entrada and o.status in ["entregue", "pronto", "cancelado"]]
    if not valid:
        return {"dias_medio": 0, "total": 0, "with_entry": len(valid)}
    # dias = (saida/pronto/cancelado - entrada). days
    # Usamos case para pegar a data de saida/conclucao
    # Para entregue usa baixada_em, para pronto usa a data estimada, para cancelado usa data de cancelamento
    days_map = []
    for o in valid:
        data_inicio = o.data_entrada.replace(tzinfo=None) if o.data_entrada.tzinfo else o.data_entrada
        if o.status == "entregue" and o.baixada_em:
            data_fim = o.baixada_em.replace(tzinfo=None) if o.baixada_em.tzinfo else o.baixada_em
        elif o.status == "pronto":
            # Pronto não tem data automática; usa data_prev ou today
            data_fim = o.data_prev.replace(tzinfo=None) if o.data_prev and o.data_prev.tzinfo else (o.data_prev or data_inicio)
        elif o.status == "cancelado":
            # sem data de cancelamento padrão; ignora ou usa data_entrada
            continue
        else:
            continue
        delta = (data_fim - data_inicio).days
        if delta >= 0:
            days_map.append(delta)
    total = len(days_map)
    medio = round(sum(days_map) / total, 2) if total else 0
    return {"dias_medio": medio, "total": total}


def most_performed_services(orders: list[OrdemServico], limit: int = 5) -> list[dict]:
    """Retorna as peças mais consumidas nas OS fornecidas, somando unidades."""
    from sqlalchemy import func
    # Pecas mais usadas nas OS
    if not orders:
        return []
    organization_id = orders[0].organization_id
    peca_rows = db.session.query(
        Peca.nome, func.sum(os_pecas.c.quantidade).label("qtd")
    ).join(
        os_pecas, os_pecas.c.peca_id == Peca.id
    ).join(OrdemServico, OrdemServico.id == os_pecas.c.os_id).filter(
        os_pecas.c.os_id.in_([o.id for o in orders]),
        OrdemServico.organization_id == organization_id,
        Peca.organization_id == organization_id,
    ).group_by(Peca.id, Peca.nome).order_by(
        func.sum(os_pecas.c.quantidade).desc(), Peca.nome, Peca.id,
    ).limit(limit).all()
    return [{"nome": row.nome, "quantidade": row.qtd} for row in peca_rows]


def most_used_parts_for_period(organization_id: int, start: datetime, end: datetime,
                               limit: int = 5) -> list[dict]:
    """Rank consumed parts for a tenant and half-open order-entry period."""
    rows = db.session.query(
        Peca.nome, func.sum(os_pecas.c.quantidade).label("qtd")
    ).join(
        os_pecas, os_pecas.c.peca_id == Peca.id
    ).join(
        OrdemServico, OrdemServico.id == os_pecas.c.os_id
    ).filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.status != "cancelado",
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
        Peca.organization_id == organization_id,
    ).group_by(Peca.id, Peca.nome).order_by(
        func.sum(os_pecas.c.quantidade).desc(), Peca.nome, Peca.id,
    ).limit(limit).all()
    return [{"nome": row.nome, "quantidade": row.qtd} for row in rows]


def period_transaction_totals(organization_id: int, start: datetime, end: datetime) -> dict:
    """Soma as contas do periodo em uma consulta limitada pelo intervalo."""
    pago = Transacao.status == "pago"
    pendente_no_prazo = (Transacao.status == "pendente") & (Transacao.data_vencimento < end)
    receita = Transacao.tipo == "receita"
    despesa = Transacao.tipo == "despesa"
    conditions = {
        "receitas": receita & pago,
        "despesas": despesa & pago,
        "a_receber": receita & pendente_no_prazo,
        "a_pagar": despesa & pendente_no_prazo,
    }
    totals = db.session.query(*(
        func.coalesce(func.sum(case((condition, Transacao.valor), else_=0)), 0).label(key)
        for key, condition in conditions.items()
    )).filter(
        Transacao.organization_id == organization_id,
        Transacao.criado_em >= start,
        Transacao.criado_em < end,
        Transacao.status.in_(("pago", "pendente")),
    ).one()
    return {key: float(getattr(totals, key)) for key in conditions}


def period_financial_summary(organization_id: int, start: datetime, end: datetime) -> dict:
    """Resumo financeiro filtrado por periodo e organizacao."""
    totals = period_transaction_totals(organization_id, start, end)
    receitas = totals["receitas"]
    despesas = totals["despesas"]
    # OS no período
    os_count = OrdemServico.query.filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
        OrdemServico.deletado_em.is_(None),
    ).count()
    # OS atrasadas no período
    os_atrasadas = OrdemServico.query.filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.data_prev < end,
        OrdemServico.status.notin_(["entregue", "cancelado"]),
        OrdemServico.deletado_em.is_(None),
    ).count()
    # Lucro bruto (receitas - despesas de pecas - comissoes)
    # Usando custo das pecas
    peca_custos = db.session.query(func.coalesce(func.sum(
        os_pecas.c.quantidade * func.coalesce(os_pecas.c.custo_unitario, Peca.custo, 0)
    ), 0)).select_from(OrdemServico).join(
        os_pecas, os_pecas.c.os_id == OrdemServico.id
    ).join(Peca, Peca.id == os_pecas.c.peca_id).filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
        OrdemServico.deletado_em.is_(None),
        Peca.organization_id == organization_id,
    ).scalar() or 0
    avulsa_custos = db.session.query(func.coalesce(func.sum(
        OSPartAvulsa.quantidade * OSPartAvulsa.custo_unitario
    ), 0)).select_from(OrdemServico).join(
        OSPartAvulsa, OSPartAvulsa.os_id == OrdemServico.id
    ).filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.data_entrada >= start,
        OrdemServico.data_entrada < end,
        OrdemServico.deletado_em.is_(None),
    ).scalar() or 0

    lucro_bruto = round(float(receitas) - float(peca_custos) - float(avulsa_custos), 2)
    margem = round((lucro_bruto / float(receitas) * 100) if float(receitas) > 0 else 0, 2)

    return {
        "receitas": round(float(receitas), 2),
        "despesas": round(float(despesas), 2),
        "lucro_bruto": lucro_bruto,
        "margem": margem,
        "os_count": os_count,
        "os_atrasadas": os_atrasadas,
        "a_receber": round(totals["a_receber"], 2),
        "a_pagar": round(totals["a_pagar"], 2),
    }


def _financial_rows_for_orders(orders: list[OrdemServico], now: datetime) -> list[dict]:
    if not orders:
        return []

    organization_id = orders[0].organization_id
    order_ids = [item.id for item in orders]
    tx_rows = db.session.query(
        Transacao.os_id,
        func.coalesce(func.sum(case(((Transacao.tipo == "receita") & (Transacao.status == "pago"), Transacao.valor), else_=0)), 0).label("paid"),
        func.coalesce(func.sum(case(((Transacao.tipo == "receita") & (Transacao.status == "pendente"), Transacao.valor), else_=0)), 0).label("pending"),
        func.coalesce(func.sum(case((
            (Transacao.tipo == "receita")
            & (Transacao.status == "pendente")
            & (Transacao.data_vencimento < now),
            Transacao.valor,
        ), else_=0)), 0).label("overdue"),
        func.min(case((
            (Transacao.tipo == "receita")
            & (Transacao.status == "pendente")
            & (Transacao.data_vencimento < now),
            Transacao.data_vencimento,
        ), else_=None)).label("oldest_due"),
        func.coalesce(func.sum(case((
            (Transacao.tipo == "receita") & (Transacao.status == "pago"),
            Transacao.comissao_valor,
        ), else_=0)), 0).label("commissions"),
    ).filter(
        Transacao.organization_id == organization_id,
        Transacao.os_id.in_(order_ids),
        Transacao.status != "cancelado",
    ).group_by(Transacao.os_id).all()
    by_order = {
        row.os_id: {
            "paid": float(row.paid or 0),
            "pending": float(row.pending or 0),
            "overdue": float(row.overdue or 0),
            "oldest_due": row.oldest_due,
            "commissions": float(row.commissions or 0),
        }
        for row in tx_rows
    }

    costs = {}
    cost_rows = db.session.execute(text(
        "SELECT op.os_id, SUM(op.quantidade * COALESCE(op.custo_unitario, p.custo, 0)) AS custo "
        "FROM os_pecas op "
        "JOIN ordens_servico o ON o.id = op.os_id "
        "JOIN pecas p ON p.id = op.peca_id "
        "WHERE op.os_id IN :ids AND o.organization_id = :organization_id "
        "AND p.organization_id = :organization_id GROUP BY op.os_id"
    ).bindparams(db.bindparam("ids", expanding=True)), {
        "ids": order_ids,
        "organization_id": organization_id,
    }).mappings()
    for row in cost_rows:
        costs[row["os_id"]] = float(row["custo"] or 0)
    custom_cost_rows = db.session.execute(text(
        "SELECT op.os_id, SUM(op.quantidade * op.custo_unitario) AS custo "
        "FROM os_pecas_avulsas op JOIN ordens_servico o ON o.id = op.os_id "
        "WHERE op.os_id IN :ids AND o.organization_id = :organization_id GROUP BY op.os_id"
    ).bindparams(db.bindparam("ids", expanding=True)), {
        "ids": order_ids,
        "organization_id": organization_id,
    }).mappings()
    for row in custom_cost_rows:
        costs[row["os_id"]] = costs.get(row["os_id"], 0) + float(row["custo"] or 0)

    result = []
    for order in orders:
        tx = by_order.get(order.id, {})
        paid = tx.get("paid", 0)
        pending = tx.get("pending", 0)
        commissions = tx.get("commissions", 0)
        overdue = tx.get("overdue", 0)
        part_cost = round(costs.get(order.id, 0), 2)
        labor_cost = order.custo_mao_obra
        result.append({
            "order": order,
            "customer": order.cliente,
            "status": order.status,
            "total": order.valor_total,
            "paid": round(paid, 2),
            "pending": round(pending, 2),
            "uncovered": round(max(0, order.valor_total - paid - pending), 2),
            "overdue": round(overdue, 2),
            "oldest_due": tx.get("oldest_due"),
            "part_cost": part_cost,
            "labor_cost": labor_cost,
            "commissions": round(commissions, 2),
            "profit": round(order.valor_total - part_cost - labor_cost - commissions, 2),
        })
    return result


def order_financial_rows(
    now: datetime | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[dict]:
    """Consolida faturamento, recebimentos, custo e atraso por OS do tenant atual."""
    now = _normalized_now(now)
    query = OrdemServico.query.options(joinedload(OrdemServico.cliente)).filter(OrdemServico.deletado_em.is_(None))
    if start is not None:
        query = query.filter(OrdemServico.data_entrada >= start)
    if end is not None:
        query = query.filter(OrdemServico.data_entrada <= end)
    result = _financial_rows_for_orders(query.all(), now)
    return sorted(result, key=lambda row: (row["overdue"], row["pending"] + row["uncovered"]), reverse=True)


def order_financial_snapshot(order: OrdemServico, now: datetime | None = None) -> dict:
    """Calcula os mesmos indicadores da tela financeira para uma unica OS."""
    return _financial_rows_for_orders([order], _normalized_now(now))[0]


def period_summary(rows: list[dict], paid_revenue: float, paid_expenses: float) -> dict:
    """Resume os indicadores das OS e transacoes do intervalo selecionado."""
    return {
        "orders": len(rows),
        "billed": round(sum(
            row["total"] for row in rows
            if row["total"] > 0 and row["pending"] + row["uncovered"] <= 0 and row.get("paid", row["total"]) >= row["total"]
        ), 2),
        "received": round(paid_revenue, 2),
        "expenses": round(paid_expenses, 2),
        "outstanding": round(sum(row["pending"] + row["uncovered"] for row in rows), 2),
        "overdue": round(sum(row["overdue"] for row in rows), 2),
        "awaiting_approval": round(sum(row["total"] for row in rows if row.get("status") == "aguardando_aprovacao"), 2),
        "awaiting_approval_count": sum(1 for row in rows if row.get("status") == "aguardando_aprovacao"),
        "order_profit": round(sum(row["profit"] for row in rows), 2),
    }


# Compatibilidade para importacoes anteriores; novos usos devem refletir o periodo filtrado.
monthly_summary = period_summary


def compare_financial_periods(organization_id: int, start: datetime, end: datetime) -> dict:
    """Compara lançamentos não cancelados e entradas de OS em intervalos contíguos."""
    if end <= start:
        raise ValueError("O período deve ter início anterior ao fim.")
    try:
        previous_start = start - (end - start)
    except OverflowError:
        previous_start = datetime.min
    periods = {}
    for label, lower, upper in [("current", start, end), ("previous", previous_start, start)]:
        revenue, expenses = db.session.query(
            func.coalesce(func.sum(case((Transacao.tipo == "receita", Transacao.valor), else_=0)), 0),
            func.coalesce(func.sum(case((Transacao.tipo == "despesa", Transacao.valor), else_=0)), 0),
        ).filter(Transacao.organization_id == organization_id, Transacao.status != "cancelado",
            Transacao.criado_em >= lower, Transacao.criado_em < upper).one()
        periods[label] = {
            "receitas": round(float(revenue), 2), "despesas": round(float(expenses), 2),
            "saldo": round(float(revenue) - float(expenses), 2),
            "ordens": OrdemServico.query.filter(OrdemServico.organization_id == organization_id,
                OrdemServico.deletado_em.is_(None), OrdemServico.data_entrada >= lower,
                OrdemServico.data_entrada < upper).count(),
        }
    periods["delta"] = {key: round(periods["current"][key] - periods["previous"][key], 2)
        for key in ("receitas", "despesas", "saldo", "ordens")}
    periods["previous_start"] = previous_start.date()
    periods["previous_last"] = (start - timedelta(days=1)).date() if start > datetime.min else None
    return periods
