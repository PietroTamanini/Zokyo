"""Fila persistente e auditavel de notificacoes externas."""
from datetime import datetime, timezone

from app.extensions import db
from app.utils.field_crypto import EncryptedJSON, EncryptedText


def _now():
    return datetime.now(timezone.utc)


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        db.UniqueConstraint("organization_id", "idempotency_key", name="uq_notification_org_key"),
        db.Index("ix_notifications_org_status_next", "organization_id", "status", "next_attempt_at", "id"),
        db.Index("ix_notifications_org_status_created", "organization_id", "status", "created_at"),
        db.Index("ix_notifications_org_event_created", "organization_id", "event_type", "created_at"),
        db.Index("ix_notifications_org_os_created", "organization_id", "os_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False, index=True)
    os_id = db.Column(db.Integer, db.ForeignKey("ordens_servico.id"), nullable=True)
    channel = db.Column(db.String(30), nullable=False, default="whatsapp")
    recipient = db.Column(EncryptedText, nullable=False)
    event_type = db.Column(db.String(80), nullable=False)
    idempotency_key = db.Column(db.String(160), nullable=False)
    payload = db.Column(EncryptedJSON, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="pending", index=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=3)
    next_attempt_at = db.Column(db.DateTime, nullable=False, default=_now, index=True)
    last_error = db.Column(EncryptedText)
    sent_at = db.Column(db.DateTime)
    provider_message_id = db.Column(db.String(255), index=True)
    provider_phone_number_id = db.Column(db.String(40))
    delivery_status = db.Column(db.String(30))
    delivery_updated_at = db.Column(db.DateTime)
    delivery_error_code = db.Column(db.Integer)
    redacted_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_now, onupdate=_now)
