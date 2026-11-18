"""Confirmações de coleta na mesma transação do evento, sem envio externo."""
from app.extensions import db
from app.models import Configuracao, MessageTemplate, Notification, Organization
from app.services.message_templates import DEFAULT_TEMPLATES, render_text
from app.utils.sanitizers import sanitize_email, sanitize_phone
from app.utils.validators import validar_email, validar_telefone

EVENT_STATUS = {
    "coleta_agendada": "agendada",
    "coleta_cancelada": "cancelada",
    "coleta_concluida": "concluida",
}


def queue_collection_event(collection, event_type):
    """Apenas prepara registros; o chamador confirma ou reverte a transação."""
    if event_type not in EVENT_STATUS:
        raise ValueError("Evento de coleta inválido.")
    if collection.status != EVENT_STATUS[event_type]:
        return []
    if event_type != "coleta_agendada":
        Notification.query.execution_options(include_all_tenants=True).filter(
            Notification.organization_id == collection.organization_id,
            Notification.idempotency_key.in_([
                f"coleta-{collection.id}-coleta_agendada-{channel}" for channel in ("email", "whatsapp")
            ]),
            Notification.status.in_(("pending", "retry", "failed", "manual_required")),
        ).update({Notification.status: "superseded",
            Notification.last_error: "Agendamento substituído pela atualização da coleta."}, synchronize_session="fetch")
    customer = collection.cliente
    company = Organization.query.execution_options(include_all_tenants=True).filter_by(
        id=collection.organization_id, ativo=True,
    ).first()
    if (not customer or not customer.ativo
        or customer.organization_id != collection.organization_id or not company):
        return []
    order = collection.os
    if event_type == "coleta_concluida" and not order:
        return []
    if order and (order.organization_id != collection.organization_id
        or order.cliente_id != customer.id or order.deletado_em):
        return []
    config = Configuracao.query.execution_options(include_all_tenants=True).filter_by(
        organization_id=collection.organization_id,
    ).first()
    context = {
        "cliente": customer.nome,
        "empresa": config.nome_empresa if config else company.nome,
        "coleta_id": str(collection.id),
        "data_agendada": collection.data_agendada.strftime("%d/%m/%Y %H:%M") if collection.data_agendada else "a combinar",
        "os_id": order.codigo_os if order else "",
    }
    contacts = {
        "email": sanitize_email(customer.email or ""),
        "whatsapp": sanitize_phone(collection.telefone_contato or customer.telefone or ""),
    }
    queued = []
    for channel in ("email", "whatsapp"):
        recipient = contacts[channel]
        if not recipient or (not validar_email(recipient) if channel == "email" else not validar_telefone(recipient, obrigatorio=True)):
            continue
        key = f"coleta-{collection.id}-{event_type}-{channel}"
        existing = Notification.query.execution_options(include_all_tenants=True).filter_by(
            organization_id=collection.organization_id, idempotency_key=key,
        ).first()
        if existing:
            queued.append(existing)
            continue
        template = MessageTemplate.query.execution_options(include_all_tenants=True).filter_by(
            organization_id=collection.organization_id, event_type=event_type, channel=channel,
        ).order_by(MessageTemplate.version.desc()).first()
        if template and not template.active:
            continue
        default = next(row for row in DEFAULT_TEMPLATES if row[0] == event_type and row[1] == channel)
        subject = render_text((template.subject or default[2]) if template else default[2], context)
        message = render_text(template.body if template else default[3], context)
        payload = {"subject": subject, "message": message, "template_context": context}
        item = Notification(organization_id=collection.organization_id, channel=channel,
            recipient=recipient, event_type=event_type, idempotency_key=key, payload=payload,
            os_id=order.id if order else None)
        db.session.add(item)
        queued.append(item)
    return queued
