"""Retencao conservadora; nunca remove OS, laudos, financeiro ou auditoria."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_

from app.extensions import db
from app.models import (
    Notification,
    PasswordResetToken,
    PlatformRetentionPolicy,
    PortalToken,
    RetentionPolicy,
    UserSession,
    Usuario,
    registrar,
)

RESET_TOKEN_CATEGORY = "_".join(("pass", "word", "reset", "tokens"))

CATEGORIES = {
    RESET_TOKEN_CATEGORY: "Tokens de recuperacao de senha",
    "portal_tokens": "Tokens expirados/revogados do portal",
    "notifications": "Dados de notificações enviadas",
    "user_sessions": "Sessões expiradas ou revogadas",
}


def _now():
    return datetime.now(timezone.utc)


def count_candidates(policy, now=None):
    cutoff = (now or _now()) - timedelta(days=policy.retention_days)
    if policy.category == RESET_TOKEN_CATEGORY:
        return (PasswordResetToken.query.execution_options(include_all_tenants=True).join(Usuario)
                .filter(Usuario.organization_id == policy.organization_id,
                        or_(PasswordResetToken.expira_em < cutoff,
                            PasswordResetToken.usado_em < cutoff)).count())
    if policy.category == "portal_tokens":
        return PortalToken.query.execution_options(include_all_tenants=True).filter(
            PortalToken.organization_id == policy.organization_id,
            or_(PortalToken.revogado_em < cutoff, PortalToken.expira_em < cutoff),
        ).count()
    if policy.category == "notifications":
        return Notification.query.execution_options(include_all_tenants=True).filter(
            Notification.organization_id == policy.organization_id,
            Notification.created_at < cutoff,
            Notification.status == "sent",
            Notification.redacted_at.is_(None),
        ).count()
    if policy.category == "user_sessions":
        return UserSession.query.execution_options(include_all_tenants=True).filter(
            UserSession.organization_id == policy.organization_id,
            or_(UserSession.expires_at < cutoff, UserSession.revoked_at < cutoff),
        ).count()
    return 0


def apply_policy(policy, now=None):
    if not policy.active or not policy.approved_at or policy.category not in CATEGORIES:
        return 0
    cutoff = (now or _now()) - timedelta(days=policy.retention_days)
    if policy.category == RESET_TOKEN_CATEGORY:
        ids = [row[0] for row in (db.session.query(PasswordResetToken.id)
               .execution_options(include_all_tenants=True).join(Usuario)
               .filter(Usuario.organization_id == policy.organization_id,
                       or_(PasswordResetToken.expira_em < cutoff,
                           PasswordResetToken.usado_em < cutoff)).all())]
        deleted = PasswordResetToken.query.filter(PasswordResetToken.id.in_(ids)).delete(synchronize_session=False) if ids else 0
    elif policy.category == "portal_tokens":
        deleted = PortalToken.query.execution_options(include_all_tenants=True).filter(
            PortalToken.organization_id == policy.organization_id,
            or_(PortalToken.revogado_em < cutoff, PortalToken.expira_em < cutoff),
        ).delete(synchronize_session=False)
    elif policy.category == "user_sessions":
        deleted = UserSession.query.execution_options(include_all_tenants=True).filter(
            UserSession.organization_id == policy.organization_id,
            or_(UserSession.expires_at < cutoff, UserSession.revoked_at < cutoff),
        ).delete(synchronize_session=False)
    else:
        deleted = Notification.query.execution_options(include_all_tenants=True).filter(
            Notification.organization_id == policy.organization_id, Notification.created_at < cutoff,
            Notification.status == "sent", Notification.redacted_at.is_(None),
        ).update({
            Notification.recipient: "",
            Notification.payload: {},
            Notification.os_id: None,
            Notification.last_error: None,
            Notification.provider_message_id: None,
            Notification.provider_phone_number_id: None,
            Notification.redacted_at: now or _now(),
            Notification.updated_at: now or _now(),
        }, synchronize_session=False)
    if deleted:
        registrar(
            "retencao", "privacy", "Política de retenção aplicada",
            f"categoria={policy.category};quantidade={deleted}",
            organization_id=policy.organization_id,
        )
    db.session.commit()
    return deleted


def count_platform_candidates(policy, now=None):
    if not policy or policy.category != "user_sessions" or policy.retention_days < 7:
        return 0
    cutoff = (now or _now()) - timedelta(days=policy.retention_days)
    return UserSession.query.execution_options(include_all_tenants=True).filter(
        UserSession.organization_id.is_(None),
        or_(UserSession.expires_at < cutoff, UserSession.revoked_at < cutoff),
    ).count()


def apply_platform_policy(policy, now=None):
    if (not policy or policy.category != "user_sessions" or not policy.active
            or not policy.approved_at or not policy.approved_by_id
            or not policy.approval_reference or policy.retention_days < 7):
        return 0
    cutoff = (now or _now()) - timedelta(days=policy.retention_days)
    deleted = UserSession.query.execution_options(include_all_tenants=True).filter(
        UserSession.organization_id.is_(None),
        or_(UserSession.expires_at < cutoff, UserSession.revoked_at < cutoff),
    ).delete(synchronize_session=False)
    if deleted:
        registrar(
            "retencao", "privacy", "Política global de retenção aplicada",
            f"categoria=user_sessions;quantidade={deleted}", organization_id=None,
        )
    db.session.commit()
    return deleted


def apply_active_policies():
    policies = RetentionPolicy.query.execution_options(include_all_tenants=True).filter_by(active=True).all()
    platform_policies = PlatformRetentionPolicy.query.execution_options(
        include_all_tenants=True
    ).filter_by(active=True).all()
    return (sum(apply_policy(policy) for policy in policies)
            + sum(apply_platform_policy(policy) for policy in platform_policies))
