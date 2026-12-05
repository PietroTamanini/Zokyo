"""Convites de usuario de uso unico e expiracao curta."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Organization, UserInvite, Usuario


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _issuer_is_authorized():
    return db.select(Usuario.id).join(Organization, Organization.id == Usuario.organization_id).where(
        Usuario.id == UserInvite.invited_by_id,
        Usuario.organization_id == UserInvite.organization_id,
        Usuario.ativo.is_(True),
        Usuario.nivel == "admin",
        Organization.ativo.is_(True),
    ).exists()


def create_invite(organization_id, email, role, invited_by_id, ttl_hours=48):
    now = datetime.now(timezone.utc)
    for old in UserInvite.query.filter_by(email=email, used_at=None, revoked_at=None).all():
        old.revoked_at = now
    raw_token = secrets.token_urlsafe(32)
    invite = UserInvite(
        organization_id=organization_id,
        email=email,
        role=role,
        token_hash=_hash(raw_token),
        invited_by_id=invited_by_id,
        expires_at=now + timedelta(hours=max(1, min(ttl_hours, 168))),
    )
    db.session.add(invite)
    return invite, raw_token


def revoke_issuer_invites(organization_id, issuer_id):
    UserInvite.query.filter_by(
        organization_id=organization_id, invited_by_id=issuer_id, used_at=None, revoked_at=None,
    ).update({UserInvite.revoked_at: datetime.now(timezone.utc)}, synchronize_session="fetch")


def find_valid_invite(raw_token):
    if not raw_token or len(raw_token) > 200:
        return None
    invite = UserInvite.query.execution_options(include_all_tenants=True).filter(
        UserInvite.token_hash == _hash(raw_token), _issuer_is_authorized(),
    ).first()
    if not invite or invite.used_at or invite.revoked_at:
        return None
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires = invite.expires_at.replace(tzinfo=None)
    return invite if expires > now else None


def claim_invite(invite):
    now = datetime.now(timezone.utc)
    return UserInvite.query.execution_options(include_all_tenants=True).filter(
        UserInvite.id == invite.id,
        UserInvite.organization_id == invite.organization_id,
        UserInvite.used_at.is_(None),
        UserInvite.revoked_at.is_(None),
        UserInvite.expires_at > now,
        _issuer_is_authorized(),
    ).update({"used_at": now}, synchronize_session=False) == 1
