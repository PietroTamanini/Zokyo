"""Regras de links publicos de acompanhamento e aprovacao."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Cliente, OrdemServico, Organization, OSHistorico, PortalToken, Usuario, registrar

PORTAL_PURPOSES = {"tracking", "budget", "client", "feedback"}


def _now():
    return datetime.now(timezone.utc)


def _hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _active_portal_parties():
    return db.select(Cliente.id).join(Organization, Organization.id == Cliente.organization_id).where(
        Cliente.id == OrdemServico.cliente_id,
        Cliente.organization_id == OrdemServico.organization_id,
        Cliente.ativo.is_(True),
        Organization.ativo.is_(True),
    ).exists()


def _lock_portal_order(order_id, organization_id):
    return db.session.execute(
        db.select(OrdemServico).where(
            OrdemServico.id == order_id,
            OrdemServico.organization_id == organization_id,
            OrdemServico.deletado_em.is_(None),
            _active_portal_parties(),
        ).execution_options(include_all_tenants=True, populate_existing=True).with_for_update()
    ).scalar_one_or_none()


def revoke_order_portal_links(organization_id, order_id, *, purpose=None):
    query = PortalToken.query.filter_by(
        organization_id=organization_id, os_id=order_id, revogado_em=None,
    )
    if purpose is not None:
        query = query.filter_by(purpose=purpose)
    query.update({PortalToken.revogado_em: _now()}, synchronize_session="fetch")


def criar_link_portal(os_obj: OrdemServico, usuario: Usuario, purpose: str, dias: int = 30) -> str:
    if purpose not in PORTAL_PURPOSES:
        raise ValueError("Finalidade de link invalida.")
    if os_obj.organization_id != usuario.organization_id or os_obj.deletado_em is not None:
        raise ValueError("Ordem de serviço não encontrada.")
    dias = min(max(int(dias), 1), 90)
    if _lock_portal_order(os_obj.id, usuario.organization_id) is None:
        raise ValueError("Ordem de serviço não encontrada.")
    now = _now()
    revoke_order_portal_links(os_obj.organization_id, os_obj.id, purpose=purpose)
    raw_token = secrets.token_urlsafe(32)
    db.session.add(PortalToken(
        organization_id=os_obj.organization_id,
        os_id=os_obj.id,
        token_hash=_hash(raw_token),
        purpose=purpose,
        criado_por_id=usuario.id,
        expira_em=now + timedelta(days=dias),
    ))
    registrar(
        "criacao", "portal", f"Link {purpose} criado para OS #{os_obj.id:04d}",
        usuario_id=usuario.id, usuario_nome=usuario.nome, organization_id=os_obj.organization_id,
    )
    return raw_token


def buscar_token_portal(raw_token: str) -> PortalToken | None:
    if not raw_token or len(raw_token) > 200:
        return None
    statement = (
        db.select(PortalToken)
        .where(
            PortalToken.token_hash == _hash(raw_token),
            db.select(OrdemServico.id).where(
                OrdemServico.id == PortalToken.os_id,
                OrdemServico.organization_id == PortalToken.organization_id,
                OrdemServico.deletado_em.is_(None),
                _active_portal_parties(),
            ).exists(),
        )
        .execution_options(include_all_tenants=True)
    )
    token = db.session.execute(statement).scalar_one_or_none()
    return token if token and token.valido else None


def decidir_orcamento(token: PortalToken, decisao: str):
    if token.purpose != "budget":
        raise ValueError("Este link não permite decidir o orçamento.")
    # Use the same lock order as link issuance and customer feedback.
    os_obj = _lock_portal_order(token.os_id, token.organization_id)
    if not os_obj:
        raise ValueError("Ordem de serviço indisponível.")
    locked_token = db.session.execute(
        db.select(PortalToken)
        .where(PortalToken.id == token.id)
        .execution_options(include_all_tenants=True, populate_existing=True)
        .with_for_update()
    ).scalar_one_or_none()
    if not locked_token:
        raise ValueError("Este link não foi encontrado.")
    token = locked_token
    if token.usado_em:
        raise ValueError("Este orçamento já recebeu uma decisão.")
    if not token.valido:
        raise ValueError("Este link foi revogado ou expirou.")
    if os_obj.orcamento_status or os_obj.orcamento_decidido_em is not None:
        raise ValueError("Este orçamento já recebeu uma decisão.")
    if decisao not in {"approved", "rejected"}:
        raise ValueError("Decisao invalida.")
    previous_status = os_obj.status
    os_obj.orcamento_status = decisao
    os_obj.orcamento_decidido_em = _now()
    token.usado_em = _now()
    if decisao == "approved" and os_obj.status == "aguardando_aprovacao":
        os_obj.status = "em_reparo"
        db.session.add(OSHistorico(
            organization_id=os_obj.organization_id,
            os_id=os_obj.id,
            usuario_id=None,
            status_anterior=previous_status,
            status_novo=os_obj.status,
        ))
    registrar(
        "status", "portal", f"Orçamento da OS #{os_obj.id:04d}: {decisao}",
        organization_id=os_obj.organization_id,
    )
