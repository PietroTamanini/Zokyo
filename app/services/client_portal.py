"""Área do cliente com concessão explícita, sessão curta e consultas delimitadas."""
import time
from datetime import datetime, timezone

from flask import g, session

from app.extensions import db
from app.models import (
    Cliente,
    OrdemServico,
    Organization,
    OSHistorico,
    PortalToken,
    Transacao,
    Usuario,
    proximo_numero_os,
    registrar,
)
from app.services.billing import assert_limit, assert_write_allowed
from app.utils.sanitizers import sanitize_text

CLIENT_SESSION_SECONDS = 1800


def client_orders(customer):
    return OrdemServico.query.filter_by(cliente_id=customer.id, organization_id=customer.organization_id).filter(
        OrdemServico.deletado_em.is_(None)).order_by(OrdemServico.data_entrada.desc(), OrdemServico.id.desc())


def client_transactions(customer):
    return Transacao.query.join(OrdemServico, Transacao.os_id == OrdemServico.id).filter(
        OrdemServico.cliente_id == customer.id,
        OrdemServico.organization_id == customer.organization_id,
        OrdemServico.deletado_em.is_(None),
        Transacao.organization_id == customer.organization_id,
        Transacao.tipo == "receita",
    ).order_by(Transacao.criado_em.desc(), Transacao.id.desc())


def client_access_context(token):
    if not token or token.purpose != "client" or not token.valido:
        return None
    host_org = getattr(g, "host_organization_id", None)
    if host_org and host_org != token.organization_id:
        return None
    order = OrdemServico.query.execution_options(include_all_tenants=True).filter_by(
        id=token.os_id, organization_id=token.organization_id).filter(OrdemServico.deletado_em.is_(None)).first()
    if not order:
        return None
    customer = Cliente.query.execution_options(include_all_tenants=True).filter_by(
        id=order.cliente_id, organization_id=token.organization_id, ativo=True).first()
    organization = Organization.query.execution_options(include_all_tenants=True).filter_by(
        id=token.organization_id, ativo=True).first()
    issuer = Usuario.query.execution_options(include_all_tenants=True).filter_by(
        id=token.criado_por_id, organization_id=token.organization_id, ativo=True).first()
    if not customer or not organization or not issuer:
        return None
    return token, customer, organization


def session_client_context():
    access = session.get("client_portal")
    keys = ("token_id", "customer_id", "organization_id")
    if (not isinstance(access, dict) or not all(type(access.get(key)) is int and 0 < access[key] <= 2147483647 for key in keys)
            or type(access.get("expires")) is not int):
        return None
    if access["expires"] <= time.time():
        return None
    token = db.session.get(PortalToken, access["token_id"], execution_options={"include_all_tenants": True})
    context = client_access_context(token)
    if not context or context[1].id != access["customer_id"] or context[2].id != access["organization_id"]:
        return None
    return context


def create_client_order(token, customer, data):
    description = data.get("descricaoProduto") or data.get("descricao") or data.get("tipo_aparelho") or ""
    defect = data.get("defeito") or data.get("defeito_alegado") or ""
    notes = data.get("observacoes") or ""
    for value, limit in ((description, 120), (defect, 5000), (notes, 5000)):
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError("Informe textos válidos dentro dos limites do formulário.")
    description = sanitize_text(description, max_length=120)
    if not description:
        raise ValueError("Informe o equipamento.")
    issuer = Usuario.query.execution_options(include_all_tenants=True).filter_by(
        id=token.criado_por_id, organization_id=token.organization_id, ativo=True).first()
    if not issuer:
        raise LookupError("Técnico responsável não encontrado")
    organization = Organization.query.execution_options(include_all_tenants=True).filter_by(
        id=token.organization_id, ativo=True).first()
    anchor = OrdemServico.query.execution_options(include_all_tenants=True).filter_by(
        id=token.os_id, organization_id=token.organization_id, cliente_id=customer.id).filter(
        OrdemServico.deletado_em.is_(None)).first()
    if token.purpose != "client" or not token.valido or not anchor or not organization or customer.organization_id != token.organization_id or not customer.ativo:
        raise PermissionError("Cliente não disponível para novas solicitações.")
    assert_write_allowed(customer.organization_id)
    count = OrdemServico.query.filter_by(organization_id=customer.organization_id).filter(
        OrdemServico.deletado_em.is_(None), OrdemServico.baixada_em.is_(None),
        OrdemServico.status.notin_(["entregue", "cancelado"])).count()
    assert_limit(customer.organization_id, "max_open_orders", count)
    order = OrdemServico(organization_id=customer.organization_id, cliente_id=customer.id,
        usuario_id=issuer.id, numero=proximo_numero_os(customer.organization_id),
        tipo_aparelho=description, defeito_alegado=sanitize_text(defect, max_length=5000) or None,
        observacoes=sanitize_text(notes, max_length=5000) or None, status="recepcao")
    db.session.add(order)
    db.session.flush()
    db.session.add(OSHistorico(organization_id=customer.organization_id, os_id=order.id,
        usuario_id=None, status_anterior=None, status_novo="recepcao"))
    registrar("criacao", "portal", f"Solicitação de atendimento os_id={order.id}",
        organization_id=customer.organization_id)
    return order


def overdue_client_total(customer):
    return float(client_transactions(customer).with_entities(db.func.coalesce(db.func.sum(Transacao.valor), 0)).order_by(None).filter(
        Transacao.status == "pendente", Transacao.data_vencimento < datetime.now(timezone.utc).replace(tzinfo=None),
    ).scalar())
