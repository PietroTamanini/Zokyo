"""Entrega confiavel de notificacoes com idempotencia e retentativas."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Cliente, ColetaAgendada, Notification, OrdemServico, Organization
from app.services.collection_notifications import EVENT_STATUS
from app.utils.email_delivery import send_email
from app.utils.whatsapp import _cloud_config, _normalizar_numero, cloud_template, enviar_whatsapp


def _now():
    return datetime.now(timezone.utc)


def _recipient_is_current(item):
    is_collection = item.event_type.startswith("coleta_")
    active_company = db.select(Organization.id).where(
        Organization.id == item.organization_id, Organization.ativo.is_(True),
    )
    if item.os_id is None and not is_collection:
        return db.session.execute(
            active_company.execution_options(include_all_tenants=True)
        ).scalar_one_or_none() is not None
    if is_collection:
        expected_status = EVENT_STATUS.get(item.event_type)
        if expected_status is None:
            return False
        raw_id = (item.payload or {}).get("template_context", {}).get("coleta_id")
        if not isinstance(raw_id, str) or len(raw_id) > 10 or not raw_id.isascii() or not raw_id.isdecimal():
            return False
        query = db.select(Cliente.email, Cliente.telefone, ColetaAgendada.telefone_contato).select_from(ColetaAgendada).join(
            Cliente, Cliente.id == ColetaAgendada.cliente_id,
        ).where(
            ColetaAgendada.id == int(raw_id),
            ColetaAgendada.organization_id == item.organization_id,
            ColetaAgendada.status == expected_status,
        )
    else:
        query = db.select(Cliente.email, Cliente.telefone)
    if item.os_id is not None:
        query = query.where(db.select(OrdemServico.id).where(
            OrdemServico.id == item.os_id,
            OrdemServico.organization_id == item.organization_id,
            OrdemServico.deletado_em.is_(None),
            OrdemServico.cliente_id == Cliente.id,
        ).exists())
    contact = db.session.execute(query.where(
        Cliente.organization_id == item.organization_id,
        Cliente.ativo.is_(True),
        active_company.exists(),
    ).execution_options(include_all_tenants=True)).one_or_none()
    if contact is None:
        return False
    if item.channel == "email":
        return bool(contact.email and contact.email.strip().casefold() == item.recipient.strip().casefold())
    phone = (contact.telefone_contato or contact.telefone) if is_collection else contact.telefone
    try:
        return _normalizar_numero(phone) == _normalizar_numero(item.recipient)
    except ValueError:
        return False


def supersede_pending_order_notifications(organization_id, os_id):
    Notification.query.filter_by(organization_id=organization_id, os_id=os_id).filter(
        Notification.status.in_(("pending", "retry")),
    ).update({
        Notification.status: "superseded",
        Notification.last_error: "Ordem de serviço indisponível.",
        Notification.updated_at: _now(),
    }, synchronize_session="fetch")


def enqueue_notification(
    organization_id, channel, recipient, payload, event_type, idempotency_key, *, os_id=None,
):
    existing = Notification.query.execution_options(include_all_tenants=True).filter_by(
        organization_id=organization_id, idempotency_key=idempotency_key
    ).first()
    if existing:
        return existing, False
    item = Notification(
        organization_id=organization_id,
        channel=channel,
        recipient=recipient,
        event_type=event_type,
        idempotency_key=idempotency_key,
        payload=payload,
        os_id=os_id,
    )
    db.session.add(item)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return Notification.query.execution_options(include_all_tenants=True).filter_by(
            organization_id=organization_id, idempotency_key=idempotency_key
        ).one(), False
    return item, True


def enqueue_whatsapp(
    organization_id, recipient, message, event_type, idempotency_key, *, os_id=None, template_context=None,
):
    payload = {"message": message}
    if template_context is not None:
        payload["template_context"] = template_context
    return enqueue_notification(
        organization_id, "whatsapp", recipient, payload, event_type, idempotency_key,
        os_id=os_id,
    )


def enqueue_email(
    organization_id, recipient, subject, message, event_type, idempotency_key, *, os_id=None,
):
    return enqueue_notification(
        organization_id, "email", recipient, {"subject": subject, "message": message}, event_type, idempotency_key,
        os_id=os_id,
    )


def process_notification(notification_id):
    item = Notification.query.execution_options(include_all_tenants=True).filter_by(id=notification_id).first()
    if not item or item.status not in {"pending", "retry"}:
        return item
    # Uma chamada web e o scheduler podem disputar a mesma notificação.
    now = _now()
    claimed = Notification.query.execution_options(include_all_tenants=True).filter(
        Notification.id == notification_id, Notification.status.in_(("pending", "retry")),
        Notification.next_attempt_at <= now,
    ).update({Notification.status: "processing", Notification.attempts: Notification.attempts + 1,
              Notification.updated_at: now}, synchronize_session=False)
    db.session.commit()
    db.session.refresh(item)
    if not claimed:
        return item

    if not _recipient_is_current(item):
        item.status = "superseded"
        item.last_error = "Ordem de serviço indisponível."
        db.session.commit()
        return item

    if item.event_type == "scheduled_report":
        from app.services.scheduled_reports import scheduled_report_delivery_allowed

        if not scheduled_report_delivery_allowed(item):
            item.status = "superseded"
            item.last_error = "Agendamento de relatório indisponível ou sem autorização."
            db.session.commit()
            return item

    if item.channel == "email":
        result = send_email(item.recipient, item.payload.get("subject", "Zokyo"), item.payload.get("message", ""))
    else:
        try:
            template = None
            if _cloud_config():
                template = cloud_template(item.event_type, item.payload.get("template_context", {}))
        except (ValueError, TypeError):
            result = {"sucesso": False, "modo": "configuracao", "retryable": False,
                      "erro": "Revise o mapeamento e as variáveis do template Meta."}
        else:
            kwargs = {"template": template} if template else {}
            result = enviar_whatsapp(item.recipient, item.payload.get("message", ""), **kwargs)
    payload = dict(item.payload)
    payload["last_result"] = result
    item.payload = payload
    item.updated_at = _now()

    if result.get("sucesso"):
        item.status = "sent"
        item.sent_at = _now()
        item.last_error = None
        if item.channel == "whatsapp" and result.get("message_id"):
            item.provider_message_id = result["message_id"]
            item.provider_phone_number_id = _cloud_config()[1]
            item.delivery_status = "accepted"
    elif result.get("modo") == "simulacao" or result.get("requires_manual_review"):
        item.status = "manual_required"
        item.last_error = result.get("erro") or result.get("aviso")
    elif result.get("retryable") is False or item.attempts >= item.max_attempts:
        item.status = "failed"
        item.last_error = result.get("erro") or result.get("aviso") or "Falha de entrega"
    else:
        delays = (1, 5, 15)
        item.status = "retry"
        item.next_attempt_at = _now() + timedelta(minutes=delays[min(item.attempts - 1, len(delays) - 1)])
        item.last_error = result.get("erro") or result.get("aviso") or "Falha temporaria"

    db.session.commit()
    if item.status == "failed":
        from app.services.operational_alerts import emit_alert
        emit_alert("critical", "notifications", f"Notificação #{item.id} falhou após {item.attempts} tentativas")
    return item


def process_pending_notifications(limit=50):
    now = _now()
    # Após queda do worker o resultado externo pode ser desconhecido: não duplicar envio.
    Notification.query.execution_options(include_all_tenants=True).filter(
        Notification.status == "processing", Notification.updated_at < now - timedelta(minutes=15),
    ).update({Notification.status: "manual_required",
              Notification.last_error: "Processamento interrompido; confira o provedor antes de reenviar.",
              Notification.updated_at: now}, synchronize_session=False)
    db.session.commit()
    items = (Notification.query.execution_options(include_all_tenants=True)
             .filter(Notification.status.in_(("pending", "retry")), Notification.next_attempt_at <= now)
             .order_by(Notification.next_attempt_at, Notification.id).limit(limit).all())
    for item in items:
        process_notification(item.id)
    return len(items)


def retry_notification(notification_id, organization_id):
    item = Notification.query.filter_by(id=notification_id, organization_id=organization_id).first()
    if not item:
        raise LookupError("Notificação não encontrada.")
    if item.status == "superseded":
        raise ValueError("Notificação substituída por uma atualização posterior.")
    if not _recipient_is_current(item):
        raise ValueError("Ordem de serviço indisponível.")
    if item.status in {"sent", "processing"} or item.redacted_at:
        raise ValueError("Notificação já enviada, em processamento ou expurgada.")
    item.status = "pending"
    item.attempts = 0
    item.next_attempt_at = _now()
    item.last_error = None
    db.session.commit()
    return item


def resend_order_notification(notification_id, organization_id, os_id):
    """Cria uma nova tentativa sem apagar o historico da notificacao original."""
    source = Notification.query.filter_by(
        id=notification_id,
        organization_id=organization_id,
        os_id=os_id,
    ).first()
    if not source:
        raise LookupError("Notificação não encontrada para esta OS.")
    if source.status == "superseded":
        raise ValueError("Notificação substituída por uma atualização posterior.")
    if not _recipient_is_current(source):
        raise ValueError("Ordem de serviço indisponível.")
    if source.redacted_at or source.status == "processing":
        raise ValueError("Notificação expurgada ou em processamento não pode ser reenviada.")

    payload = dict(source.payload or {})
    payload.pop("last_result", None)
    item, _created = enqueue_notification(
        organization_id,
        source.channel,
        source.recipient,
        payload,
        source.event_type,
        f"manual-resend-{source.id}-{uuid4().hex}",
        os_id=os_id,
    )
    return item
