"""Escopo central de tenant para consultas e novos registros ORM."""
from flask import g, has_request_context
from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

_registered = False
_tenant_model_names = frozenset()


def resolve_tenant_from_host(host: str, base_domain: str):
    """Resolve a organizacao pelo host da requisicao.

    Delegacao para o servico centralizado de resolucao de dominio
    (app/services/domain_resolution.py), que considera subdominio,
    dominio customizado do tenant e dominio customizado do site publico.
    """
    from app.services.domain_resolution import resolve_organization_from_host

    return resolve_organization_from_host(host, base_domain)


def register_tenant_scope():
    global _registered, _tenant_model_names
    if _registered:
        return
    _registered = True

    from app.models import (
        BillingEvent,
        CaixaMovimento,
        CaixaSessao,
        Cliente,
        ColetaAgendada,
        Configuracao,
        ConsentRecord,
        DataSubjectRequest,
        DefeitoPadrao,
        Equipamento,
        EventoLog,
        FeedbackAggregate,
        Fornecedor,
        InventarioSessao,
        InventoryLot,
        InventoryMovement,
        LaudoCounter,
        LaudoEvento,
        LaudoFoto,
        LaudoTecnico,
        LaudoTemplate,
        MessageTemplate,
        Notification,
        OrdemServico,
        OrderSignature,
        OrganizationSubscription,
        OSFoto,
        OSHistorico,
        Peca,
        PortalToken,
        PrivacyIncident,
        PurchaseRequest,
        PurchaseRequestLine,
        RetentionPolicy,
        SavedReport,
        ServiceChecklistTemplate,
        ServiceExecution,
        StockReservation,
        TenantSite,
        Transacao,
        UserInvite,
        UserSession,
        Usuario,
    )
    tenant_models = (
        BillingEvent, CaixaMovimento, CaixaSessao, Cliente, ColetaAgendada, Configuracao, ConsentRecord,
        DataSubjectRequest, DefeitoPadrao, EventoLog, FeedbackAggregate,
        Equipamento, Fornecedor, LaudoCounter, LaudoEvento, LaudoFoto, LaudoTemplate, LaudoTecnico, Notification, OrdemServico,
        InventarioSessao, InventoryLot, InventoryMovement, OSFoto, OSHistorico, OrderSignature,
        OrganizationSubscription, Peca, PortalToken, PrivacyIncident, PurchaseRequest, PurchaseRequestLine,
        RetentionPolicy, StockReservation, Transacao, MessageTemplate, SavedReport,
        ServiceChecklistTemplate, ServiceExecution, TenantSite, UserInvite, UserSession, Usuario,
    )
    _tenant_model_names = frozenset(model.__name__ for model in tenant_models)

    @event.listens_for(Session, "do_orm_execute")
    def add_tenant_filter(execute_state):
        organization_id = getattr(g, "organization_id", None) if has_request_context() else None
        if not organization_id or not execute_state.is_select or execute_state.execution_options.get("include_all_tenants"):
            return
        statement = execute_state.statement
        for model in tenant_models:
            statement = statement.options(
                with_loader_criteria(model, lambda cls: cls.organization_id == organization_id, include_aliases=True)
            )
        execute_state.statement = statement

    @event.listens_for(Session, "before_flush")
    def assign_tenant(session, _flush_context, _instances):
        organization_id = getattr(g, "organization_id", None) if has_request_context() else None
        if not organization_id:
            return
        for obj in session.new:
            if isinstance(obj, tenant_models) and getattr(obj, "organization_id", None) is None:
                obj.organization_id = organization_id
        for obj in session.dirty.union(session.deleted):
            if isinstance(obj, tenant_models) and obj.organization_id != organization_id:
                raise ValueError(
                    f"Operacao entre tenants bloqueada para {type(obj).__name__}: "
                    f"tenant {obj.organization_id}, contexto {organization_id}."
                )
