"""Processamento isolado de relatorios gerenciais agendados."""
import re
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import OrdemServico, Organization, SavedReport, Transacao
from app.services.notifications import enqueue_email
from app.utils.permissions import has_permission


def report_period(start_value, end_value, *, today=None):
    today = today or date.today()
    try:
        start = date.fromisoformat(start_value)
    except (TypeError, ValueError):
        start = today.replace(day=1)
    try:
        end = date.fromisoformat(end_value)
    except (TypeError, ValueError):
        end = today
    if end < start:
        start, end = end, start
    if end - start > timedelta(days=366):
        start = end - timedelta(days=366)
    end_dt = datetime.max if end == date.max else datetime.combine(end + timedelta(days=1), time.min)
    return start, end, datetime.combine(start, time.min), end_dt


def _now():
    return datetime.now(timezone.utc)


def _next_run(now, frequency):
    return now + {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}[frequency]


def _owner_can_export(report):
    owner = report.user
    return (
        owner is not None and owner.organization_id == report.organization_id
        and has_permission(owner, "relatorios.manage")
        and has_permission(owner, "relatorios.export")
    )


def scheduled_report_delivery_allowed(notification):
    match = re.fullmatch(r"scheduled-report-([1-9][0-9]{0,9})-\d{4}-\d{2}-\d{2}", notification.idempotency_key)
    if not match:
        return False
    report = SavedReport.query.execution_options(include_all_tenants=True).options(
        joinedload(SavedReport.user),
    ).filter_by(id=int(match[1]), organization_id=notification.organization_id, active=True).first()
    return bool(report and report.recipient == notification.recipient and _owner_can_export(report))


def process_scheduled_reports(limit=50):
    now = _now()
    due = SavedReport.query.execution_options(include_all_tenants=True).filter(
        SavedReport.active.is_(True), SavedReport.next_run_at <= now,
        db.select(Organization.id).where(
            Organization.id == SavedReport.organization_id, Organization.ativo.is_(True),
        ).exists(),
    )
    candidates = due.with_entities(SavedReport.id).order_by(SavedReport.next_run_at, SavedReport.id).limit(limit).all()
    queued = 0
    for (report_id,) in candidates:
        report = due.filter(SavedReport.id == report_id).with_for_update().populate_existing().first()
        if report is None:
            db.session.rollback()
            continue
        if not _owner_can_export(report):
            report.active = False
            db.session.commit()
            continue
        filters = report.filters or {}
        start, end, start_dt, end_dt = report_period(filters.get("inicio"), filters.get("fim"), today=now.date())
        options = {"include_all_tenants": True}
        orders = db.session.execute(
            db.select(func.count(OrdemServico.id)).where(
                OrdemServico.organization_id == report.organization_id,
                OrdemServico.deletado_em.is_(None),
                OrdemServico.data_entrada >= start_dt, OrdemServico.data_entrada < end_dt,
            ).execution_options(**options)
        ).scalar_one()
        totals = dict(db.session.execute(
            db.select(Transacao.tipo, func.coalesce(func.sum(Transacao.valor), 0)).where(
                Transacao.organization_id == report.organization_id,
                Transacao.tipo.in_(("receita", "despesa")), Transacao.status == "pago",
                Transacao.criado_em >= start_dt, Transacao.criado_em < end_dt,
            ).group_by(Transacao.tipo).execution_options(**options)
        ).all())
        revenues = totals.get("receita", 0)
        expenses = totals.get("despesa", 0)
        body = (
            f"Relatório: {report.name}\nPer\u00edodo: {start:%d/%m/%Y} a {end:%d/%m/%Y}\n\nOrdens: {orders}\n"
            f"Receitas pagas: R$ {float(revenues):.2f}\nDespesas pagas: R$ {float(expenses):.2f}\n"
            f"Saldo: R$ {float(revenues - expenses):.2f}\n"
        )
        report.last_run_at = now
        report.next_run_at = _next_run(now, report.frequency)
        _, created = enqueue_email(
            report.organization_id, report.recipient, f"Relatório agendado - {report.name}", body,
            "scheduled_report", f"scheduled-report-{report.id}-{now.date().isoformat()}",
        )
        db.session.commit()
        queued += int(created)
    return queued
