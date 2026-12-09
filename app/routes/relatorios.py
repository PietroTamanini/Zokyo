"""Relatórios gerenciais e exportações autorizadas."""
import csv
import io
from datetime import date, datetime, time, timedelta

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from sqlalchemy import case, func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Cliente, Configuracao, OrdemServico, SavedReport, Transacao, registrar
from app.models.ordem_servico import STATUS_OS_LABELS
from app.services.customer_feedback import satisfaction_summary
from app.services.financial_analytics import _financial_rows_for_orders, _normalized_now, compare_financial_periods
from app.services.scheduled_reports import report_period
from app.services.service_profitability import rank_service_profitability
from app.services.supplier_prices import latest_supplier_prices
from app.utils.permissions import has_permission, permission_required
from app.utils.sanitizers import sanitize_email, sanitize_text
from app.utils.spreadsheet import safe_spreadsheet_text
from app.utils.validators import validar_email

relatorios_bp = Blueprint("relatorios", __name__, url_prefix="/relatorios")


def _periodo():
    return report_period(request.args.get("inicio"), request.args.get("fim"))


def _dados():
    start, end, start_dt, end_dt = _periodo()
    orders = (
        OrdemServico.query
        .filter(OrdemServico.organization_id == g.organization_id, OrdemServico.deletado_em.is_(None), OrdemServico.data_entrada >= start_dt, OrdemServico.data_entrada < end_dt)
        .options(joinedload(OrdemServico.cliente))
        .order_by(OrdemServico.data_entrada.desc())
        .all()
    )
    totals = db.session.query(
        func.coalesce(func.sum(case((Transacao.tipo == "receita", Transacao.valor), else_=0)), 0),
        func.coalesce(func.sum(case((Transacao.tipo == "despesa", Transacao.valor), else_=0)), 0),
    ).filter(
        Transacao.organization_id == g.organization_id,
        Transacao.criado_em >= start_dt,
        Transacao.criado_em < end_dt,
        Transacao.status != "cancelado",
    ).one()
    revenues = float(totals[0] or 0)
    expenses = float(totals[1] or 0)
    status_counts = dict(
        db.session.query(OrdemServico.status, func.count(OrdemServico.id))
        .filter(OrdemServico.organization_id == g.organization_id, OrdemServico.deletado_em.is_(None), OrdemServico.data_entrada >= start_dt, OrdemServico.data_entrada < end_dt)
        .group_by(OrdemServico.status)
        .all()
    )
    durations = [
        (item.data_saida.replace(tzinfo=None) - item.data_entrada.replace(tzinfo=None)).total_seconds() / 3600
        for item in orders if item.status == "entregue" and item.data_saida and item.data_entrada
        and item.data_saida.replace(tzinfo=None) >= item.data_entrada.replace(tzinfo=None)
    ]
    average_hours = sum(durations) / len(durations) if durations else 0
    approved_quotes = sum(item.orcamento_status in {"approved", "aprovado"} for item in orders)
    rejected_quotes = sum(item.orcamento_status in {"rejected", "rejeitado"} for item in orders)
    decided_quotes = approved_quotes + rejected_quotes
    recurring_clients = db.session.query(func.count()).select_from(
        db.session.query(OrdemServico.cliente_id)
        .filter(
            OrdemServico.organization_id == g.organization_id,
            OrdemServico.deletado_em.is_(None),
            OrdemServico.data_entrada >= start_dt,
            OrdemServico.data_entrada < end_dt,
        )
        .group_by(OrdemServico.cliente_id)
        .having(func.count(OrdemServico.id) > 1)
        .subquery()
    ).scalar() or 0
    inactive_since = datetime.combine(date.today() - timedelta(days=90), time.min)
    active_client_count = Cliente.query.filter_by(organization_id=g.organization_id, ativo=True).count()
    recently_active_clients = db.session.query(func.count(func.distinct(OrdemServico.cliente_id))).filter(
        OrdemServico.organization_id == g.organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.data_entrada >= inactive_since,
    ).scalar() or 0
    financial_rows = _financial_rows_for_orders(
        [item for item in orders if item.status != "cancelado"], _normalized_now(),
    )
    billed = round(sum(row["total"] for row in financial_rows), 2)
    profit = round(sum(row["profit"] for row in financial_rows), 2)
    return {
        "inicio": start, "fim": end, "ordens": orders,
        "comparativo": compare_financial_periods(g.organization_id, start_dt, end_dt),
        "receitas": revenues, "despesas": expenses, "saldo": revenues - expenses,
        "status_counts": status_counts,
        "margem_estimada": profit,
        "faturamento_projetado": billed,
        "custos_pecas": round(sum(row["part_cost"] for row in financial_rows), 2),
        "custos_mao_obra": round(sum(row["labor_cost"] for row in financial_rows), 2),
        "comissoes_pagas": round(sum(row["commissions"] for row in financial_rows), 2),
        "margem_percentual": round(profit / billed * 100, 2) if billed > 0 else 0,
        "concluidas_com_tempo": len(durations),
        "tempo_medio_horas": average_hours,
        "conversao_orcamento": (approved_quotes / decided_quotes * 100) if decided_quotes else 0,
        "os_em_garantia": sum(item.em_garantia for item in orders),
        "clientes_recorrentes": int(recurring_clients),
        "clientes_inativos": max(0, int(active_client_count or 0) - int(recently_active_clients or 0)),
        "satisfacao": satisfaction_summary(g.organization_id),
    }



@relatorios_bp.route("")
@permission_required("relatorios.view", api=False)
def index():
    return render_template(
        "pages/relatorios.html", active="relatorios", dados=_dados(), status_labels={**STATUS_OS_LABELS, **Configuracao.get().get_os_status_map()},
        saved_reports=SavedReport.query.filter_by(user_id=session["usuario_id"]).order_by(SavedReport.name).all(),
    )


@relatorios_bp.route("/precos-fornecedores")
@permission_required("relatorios.view", api=False)
def supplier_prices():
    search = sanitize_text(request.args.get("q", ""), max_length=100)
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = 50
    total, rows = latest_supplier_prices(g.organization_id, search, page, per_page)
    return render_template(
        "pages/relatorio_precos_fornecedores.html",
        active="relatorios", search=search, rows=rows, page=page,
        pages=max(1, (total + per_page - 1) // per_page), total=total,
    )


@relatorios_bp.route("/rentabilidade-servicos")
@permission_required("relatorios.view", api=False)
def service_profitability():
    start, end, start_dt, end_dt = _periodo()
    rows = rank_service_profitability(g.organization_id, start_dt, end_dt)
    return render_template(
        "pages/relatorio_rentabilidade_servicos.html",
        active="relatorios", start=start, end=end, rows=rows,
    )


@relatorios_bp.route("/salvos", methods=["POST"])
@permission_required("relatorios.view", api=False)
def save_report():
    name = sanitize_text(request.form.get("nome", ""), max_length=120)
    recipient = sanitize_email(request.form.get("destinatario", ""))
    frequency = request.form.get("frequencia", "") or None
    if frequency and not has_permission(g.current_user, "relatorios.export"):
        abort(403)
    if not name or (frequency and frequency not in {"daily", "weekly", "monthly"}):
        flash("Nome ou frequencia invalida.", "error")
        return redirect(url_for("relatorios.index"))
    if frequency and not validar_email(recipient):
        flash("E-mail é obrigatório para agendamento.", "error")
        return redirect(url_for("relatorios.index"))
    now = datetime.now()
    report = SavedReport(
        user_id=session["usuario_id"], name=name,
        filters={"inicio": request.form.get("inicio", ""), "fim": request.form.get("fim", "")},
        frequency=frequency, recipient=recipient or None,
        next_run_at=(now + timedelta(days=1)) if frequency else None,
    )
    db.session.add(report)
    db.session.flush()
    registrar("criacao", "relatorios", f"Relatorio salvo #{report.id} criado", f"frequencia={frequency or 'manual'}")
    db.session.commit()
    flash("Relatório salvo.", "success")
    return redirect(url_for("relatorios.index"))


@relatorios_bp.route("/salvos/<int:report_id>/excluir", methods=["POST"])
@permission_required("relatorios.view", api=False)
def delete_saved_report(report_id):
    report = SavedReport.query.filter_by(id=report_id, user_id=session["usuario_id"]).first_or_404()
    db.session.delete(report)
    registrar("exclusao", "relatorios", f"Relatorio salvo #{report_id} removido")
    db.session.commit()
    flash("Relatório salvo removido.", "success")
    return redirect(url_for("relatorios.index"))


@relatorios_bp.route("/ordens.csv")
@permission_required("relatorios.export", api=False)
def ordens_csv():
    dados = _dados()
    status_labels = {**STATUS_OS_LABELS, **Configuracao.get().get_os_status_map()}
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["OS", "Entrada", "Cliente", "Equipamento", "Status", "Técnico", "Total"])
    for order in dados["ordens"]:
        values = [
            order.id, order.data_entrada.strftime("%d/%m/%Y") if order.data_entrada else "",
            order.cliente.nome if order.cliente else "",
            " ".join(filter(None, [order.tipo_aparelho, order.marca, order.modelo])),
            status_labels.get(order.status, order.status), order.tecnico_nome, f"{order.valor_total:.2f}",
        ]
        writer.writerow([safe_spreadsheet_text(value) for value in values])
    return Response(
        "\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=ordens-periodo.csv", "X-Content-Type-Options": "nosniff"},
    )


@relatorios_bp.route("/gerencial.xlsx")
@permission_required("relatorios.export", api=False)
def gerencial_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Font

    dados = _dados()
    status_labels = {**STATUS_OS_LABELS, **Configuracao.get().get_os_status_map()}
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumo"
    summary.append(["Periodo", f"{dados['inicio']:%d/%m/%Y} a {dados['fim']:%d/%m/%Y}"])
    summary.append(["Ordens", len(dados["ordens"])])
    summary.append(["Receitas", dados["receitas"]])
    summary.append(["Despesas", dados["despesas"]])
    summary.append(["Saldo", dados["saldo"]])
    for label, key in [("Faturamento projetado das OS", "faturamento_projetado"),
        ("Custo de peças", "custos_pecas"), ("Custo de mão de obra", "custos_mao_obra"),
        ("Comissões pagas", "comissoes_pagas"), ("Lucro projetado das OS", "margem_estimada"),
        ("Margem projetada (%)", "margem_percentual"), ("Tempo médio de reparo (h)", "tempo_medio_horas"),
        ("Entregues com duração válida", "concluidas_com_tempo")]:
        summary.append([label, dados[key]])
    summary.append(["Critério", "OS com entrada no período, sem canceladas/excluídas. Lucro projetado não é lucro líquido contábil."])
    summary["A1"].font = Font(bold=True)
    comparison = workbook.create_sheet("Comparativo")
    comparison.append(["Indicador", "Atual", "Anterior", "Diferença"])
    comparison.append(["Período anterior", str(dados["comparativo"]["previous_start"]), str(dados["comparativo"]["previous_last"])])
    for key in ("receitas", "despesas", "saldo", "ordens"):
        comparison.append([key, dados["comparativo"]["current"][key],
            dados["comparativo"]["previous"][key], dados["comparativo"]["delta"][key]])
    orders = workbook.create_sheet("Ordens")
    orders.append(["OS", "Entrada", "Cliente", "Equipamento", "Status", "Técnico", "Total"])
    for cell in orders[1]:
        cell.font = Font(bold=True)
    for order in dados["ordens"]:
        orders.append([
            order.id, order.data_entrada.date() if order.data_entrada else None,
            safe_spreadsheet_text(order.cliente.nome if order.cliente else ""),
            safe_spreadsheet_text(" ".join(filter(None, [order.tipo_aparelho, order.marca, order.modelo]))),
            safe_spreadsheet_text(status_labels.get(order.status, order.status)), safe_spreadsheet_text(order.tecnico_nome), order.valor_total,
        ])
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name="relatorio-gerencial.xlsx",
    )


@relatorios_bp.route("/gerencial.pdf")
@permission_required("relatorios.export", api=False)
def gerencial_pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    dados = _dados()
    status_labels = {**STATUS_OS_LABELS, **Configuracao.get().get_os_status_map()}
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    styles = getSampleStyleSheet()
    rows = [["OS", "Entrada", "Cliente", "Status", "Total"]]
    for order in dados["ordens"][:500]:
        rows.append([
            str(order.id), order.data_entrada.strftime("%d/%m/%Y") if order.data_entrada else "",
            (order.cliente.nome if order.cliente else "")[:45], status_labels.get(order.status, order.status),
            f"R$ {order.valor_total:.2f}",
        ])
    table = Table(rows, colWidths=[18 * mm, 28 * mm, 72 * mm, 38 * mm, 28 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story = [
        Paragraph("Relatório gerencial", styles["Title"]),
        Paragraph(f"Periodo: {dados['inicio']:%d/%m/%Y} a {dados['fim']:%d/%m/%Y}", styles["Normal"]),
        Spacer(1, 5 * mm),
        Paragraph(
            f"Ordens: {len(dados['ordens'])} | Receitas: R$ {dados['receitas']:.2f} | "
            f"Despesas: R$ {dados['despesas']:.2f} | Saldo: R$ {dados['saldo']:.2f}", styles["Normal"],
        ),
        Spacer(1, 5 * mm),
        Paragraph("Resultado projetado das OS", styles["Heading2"]),
        Paragraph(
            f"Faturamento: R$ {dados['faturamento_projetado']:.2f} | Peças: R$ {dados['custos_pecas']:.2f} | "
            f"Mão de obra: R$ {dados['custos_mao_obra']:.2f} | Comissões pagas: R$ {dados['comissoes_pagas']:.2f} | "
            f"Lucro projetado: R$ {dados['margem_estimada']:.2f} | Margem: {dados['margem_percentual']:.2f}%",
            styles["Normal"],
        ),
        Paragraph("OS com entrada no período, sem canceladas/excluídas. Não é lucro líquido contábil.", styles["Normal"]),
        Paragraph(f"Tempo médio de reparo: {dados['tempo_medio_horas']:.1f} h; "
            f"{dados['concluidas_com_tempo']} entregues com duração válida.", styles["Normal"]),
        Spacer(1, 5 * mm),
        Paragraph("Comparativo com o período anterior", styles["Heading2"]),
        Paragraph("Lançamentos pagos e pendentes, sem cancelados. Diferença = atual menos anterior.", styles["Normal"]),
        Table([["Indicador", "Atual", "Anterior", "Diferença"]] + [
            [key, str(dados["comparativo"]["current"][key]), str(dados["comparativo"]["previous"][key]),
                str(dados["comparativo"]["delta"][key])] for key in ("receitas", "despesas", "saldo", "ordens")
        ], repeatRows=1),
        Spacer(1, 5 * mm), table,
    ]
    document.build(story)
    output.seek(0)
    return send_file(output, mimetype="application/pdf", as_attachment=True, download_name="relatorio-gerencial.pdf")
