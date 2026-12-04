"""Criacao, envio e consumo seguro de recuperacao de senha."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app, g

from app.extensions import db
from app.models import Organization, PasswordResetToken, Usuario, registrar
from app.utils.public_links import public_token_url


def _now():
    return datetime.now(timezone.utc)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _lock_user(user_id: int) -> Usuario | None:
    return db.session.get(
        Usuario, user_id, populate_existing=True, with_for_update=True,
        execution_options={"include_all_tenants": True},
    )


def invalidate_reset_tokens(user_id: int):
    PasswordResetToken.query.filter_by(usuario_id=user_id, usado_em=None).update({"usado_em": _now()})


def _account_available(user):
    if not user or not user.ativo:
        return False
    if user.organization_id is None:
        return True
    return db.session.execute(
        db.select(Organization.id).where(
            Organization.id == user.organization_id, Organization.ativo.is_(True),
        ).execution_options(include_all_tenants=True)
    ).scalar_one_or_none() is not None


def criar_token(usuario: Usuario, ip: str) -> tuple[PasswordResetToken, str]:
    usuario = _lock_user(usuario.id)
    if not _account_available(usuario):
        raise ValueError("Conta indisponível para recuperação de senha.")
    now = _now()
    raw_token = secrets.token_urlsafe(32)
    token = PasswordResetToken(
        usuario_id=usuario.id,
        token_hash=_hash(raw_token),
        expira_em=now + timedelta(minutes=current_app.config["PASSWORD_RESET_TTL_MINUTES"]),
        solicitado_ip_hash=_hash(ip or "unknown"),
    )
    db.session.add(token)
    registrar(
        "senha",
        "usuarios",
        "Recuperacao de senha solicitada.",
        usuario_id=usuario.id,
        usuario_nome=usuario.nome,
        organization_id=usuario.organization_id,
    )
    return token, raw_token


def localizar_token(raw_token: str, *, host_organization_id: int | None = None) -> PasswordResetToken | None:
    if not raw_token or len(raw_token) > 200:
        return None
    token = PasswordResetToken.query.filter_by(token_hash=_hash(raw_token), usado_em=None).first()
    if not token:
        return None
    expires = token.expira_em
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    usuario = db.session.get(
        Usuario, token.usuario_id, execution_options={"include_all_tenants": True}
    )
    if host_organization_id is not None and (usuario is None or usuario.organization_id != host_organization_id):
        return None
    return token if expires > _now() and _account_available(usuario) else None


def consumir_token(token: PasswordResetToken, nova_senha: str):
    usuario = _lock_user(token.usuario_id)
    if not _account_available(usuario):
        raise ValueError("Token de redefinição inválido.")
    now = _now()
    claimed = PasswordResetToken.query.filter(
        PasswordResetToken.id == token.id,
        PasswordResetToken.usuario_id == usuario.id,
        PasswordResetToken.usado_em.is_(None),
        PasswordResetToken.expira_em > now,
    ).update({"usado_em": now}, synchronize_session=False)
    if claimed != 1:
        raise ValueError("Token de redefinição inválido.")
    g.organization_id = usuario.organization_id
    g.current_organization = usuario.organization
    usuario.set_senha(nova_senha)
    usuario.must_change_password = False
    usuario.security_version += 1
    from app.services.user_sessions import revoke_all
    revoke_all(token.usuario_id, "redefinicao de senha")
    invalidate_reset_tokens(token.usuario_id)
    registrar(
        "senha",
        "usuarios",
        "Senha redefinida por token de recuperacao.",
        usuario_id=token.usuario_id,
        usuario_nome=usuario.nome,
        organization_id=usuario.organization_id,
    )


def enviar_link(usuario: Usuario, raw_token: str):
    link = public_token_url("auth.redefinir_senha", raw_token, usuario.organization_id)
    if current_app.testing:
        current_app.extensions.setdefault("password_reset_outbox", []).append({"to": usuario.email, "link": link})
        return
    if not current_app.config.get("SMTP_HOST") or not current_app.config.get("MAIL_FROM"):
        current_app.logger.error("Recuperação solicitada, mas SMTP_HOST/MAIL_FROM não estão configurados.")
        return
    from app.utils.email_delivery import send_email

    result = send_email(
        usuario.email,
        "Redefinição de senha - Zokyo",
        f"Olá, {usuario.nome}.\n\nRecebemos uma solicitação para redefinir a senha da sua conta Zokyo.\n\nUse este link para escolher uma nova senha. Ele expira em breve e só pode ser usado uma vez:\n{link}\n\nSe você não solicitou esta alteração, ignore esta mensagem.",
    )
    if not result.get("sucesso"):
        current_app.logger.warning("A entrega do e-mail de recuperação não foi confirmada.")
