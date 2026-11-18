"""Acoes de empresas e admins de tenant no admin global."""

from flask import abort, flash

from app.admin.constants import SUBSCRIPTION_STATUSES
from app.admin.security import temporary_password
from app.extensions import db
from app.models import Organization, OrganizationSubscription, Plan, Usuario, registrar
from app.services.domain_resolution import DomainResolutionError, validate_unique_domain
from app.services.tenant_provisioning import TenantProvisioningError, provision_tenant, sync_tenant_dns, tenant_hostname
from app.services.tenant_site_service import TenantSiteError, set_custom_domain
from app.services.user_credentials import send_initial_credentials
from app.utils.auth import validar_senha_forte
from app.utils.sanitizers import sanitize_text
from app.utils.validators import validar_email


def _selected_plan(form):
    raw_id = form.get("plan_id")
    if raw_id in (None, ""):
        return None
    try:
        plan_id = int(raw_id)
    except (TypeError, ValueError):
        abort(400)
    if not 1 <= plan_id <= 2_147_483_647:
        abort(400)
    plan = db.session.get(Plan, plan_id)
    if not plan or not plan.ativo:
        abort(400)
    return plan


def create_organization_from_form(form) -> tuple[bool, str]:
    plan = _selected_plan(form)
    plan_id = plan.id if plan else None
    provided_password = form.get("owner_password") or ""
    owner_password = provided_password or temporary_password()
    try:
        organization, _owner = provision_tenant(
            name=form.get("name", ""),
            slug=form.get("slug", ""),
            owner_name=form.get("owner_name", ""),
            owner_email=form.get("owner_email", ""),
            owner_password=owner_password,
            plan_id=plan_id,
            trial_days=form.get("trial_days", 14, type=int) or 14,
            active=form.get("active") == "on",
            provision_dns=bool(form.get("provision_dns")),
            custom_domain=form.get("custom_domain", ""),
            site_hospedado=form.get("site_hospedado") == "on",
        )
        _owner.must_change_password = not bool(provided_password)
        db.session.commit()
    except TenantProvisioningError as exc:
        db.session.rollback()
        return False, str(exc)
    fallback_domain = tenant_hostname(organization.subdomain)
    message = f"Empresa criada: {fallback_domain}."
    if form.get("custom_domain", "").strip():
        message += f" Domínio próprio: {organization.custom_domain}."
    delivery = send_initial_credentials(_owner, organization.nome, owner_password)
    if delivery.get("sucesso"):
        message += " As credenciais iniciais foram enviadas para o e-mail do responsável."
    else:
        message += " Não foi possível enviar o e-mail de credenciais; configure o SMTP e reenvie a senha manualmente."
    return True, message


def update_organization_from_form(organization_id: int, form) -> None:
    organization = get_organization_or_404(organization_id)
    name = sanitize_text(form.get("name", ""), max_length=200)
    if name:
        organization.nome = name
    if "organization_domain" in form:
        requested_domain = (form.get("organization_domain") or "").strip()
        try:
            organization.custom_domain = (
                validate_unique_domain(requested_domain, organization_id=organization.id)
                if requested_domain
                else tenant_hostname(organization.subdomain)
            )
        except DomainResolutionError as exc:
            raise TenantSiteError(str(exc)) from exc
    if "custom_domain" in form:
        set_custom_domain(organization.id, form.get("custom_domain", ""))
    organization.ativo = form.get("active") == "on"
    _apply_subscription(organization, form)
    if form.get("sync_dns") == "on":
        ensure_domain(organization)
        sync_tenant_dns(organization)
    db.session.commit()


def create_tenant_admin_from_form(organization_id: int, form) -> None:
    organization = get_organization_or_404(organization_id)
    name = sanitize_text(form.get("owner_name", ""), max_length=120)
    email = (form.get("owner_email") or "").strip().lower()
    password = form.get("owner_password") or temporary_password()
    if len(name) < 2 or not validar_email(email):
        flash("Nome ou e-mail do admin invalido.", "error")
        return
    if Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email).first():
        flash("E-mail ja cadastrado.", "error")
        return
    if form.get("owner_password"):
        errors = validar_senha_forte(password)
        if errors:
            flash("Senha invalida: " + " ".join(errors), "error")
            return
    user = Usuario(
        organization_id=organization.id,
        nome=name,
        email=email,
        nivel="admin",
        ativo=True,
        onboarding_completed=False,
    )
    user.set_senha(password)
    user.must_change_password = not bool(form.get("owner_password"))
    db.session.add(user)
    db.session.commit()
    delivery = send_initial_credentials(user, organization.nome, password)
    if delivery.get("sucesso"):
        flash(f"Admin criado para {organization.nome}. As credenciais foram enviadas para {email}.", "success")
    else:
        flash("Admin criado, mas o e-mail não foi enviado. Configure o SMTP para entregar a senha temporária.", "warning")


def reset_tenant_admin_password(user_id: int) -> Usuario:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or not 1 <= user_id <= 2_147_483_647:
        abort(404)
    user = db.session.execute(
        db.select(Usuario)
        .where(Usuario.id == user_id, Usuario.organization_id.is_not(None))
        .execution_options(include_all_tenants=True)
    ).scalar_one_or_none()
    if not user:
        abort(404)
    password = temporary_password()
    user.set_senha(password)
    user.must_change_password = True
    user.security_version += 1
    from app.services.user_sessions import revoke_all

    revoked = revoke_all(user.id, "reset pelo admin global")
    registrar("seguranca", "usuarios", f"Credenciais do usuário #{user.id} redefinidas pelo administrador global",
              f"sessoes_revogadas={revoked}", organization_id=user.organization_id)
    db.session.commit()
    delivery = send_initial_credentials(user, user.organization.nome, password)
    if delivery.get("sucesso"):
        flash(f"Senha temporária redefinida e enviada para {user.email}.", "success")
    else:
        flash("Senha temporária redefinida, mas o e-mail não foi enviado. Configure o SMTP.", "warning")
    return user


def sync_organization_dns(organization_id: int) -> None:
    organization = get_organization_or_404(organization_id)
    ensure_domain(organization)
    sync_tenant_dns(organization)
    db.session.commit()


def get_organization_or_404(organization_id: int) -> Organization:
    if isinstance(organization_id, bool) or not isinstance(organization_id, int) or not 1 <= organization_id <= 2_147_483_647:
        abort(404)
    organization = db.session.execute(
        db.select(Organization).where(Organization.id == organization_id).execution_options(include_all_tenants=True)
    ).scalar_one_or_none()
    if not organization:
        abort(404)
    return organization


def ensure_domain(organization: Organization) -> None:
    if not organization.custom_domain and organization.subdomain:
        organization.custom_domain = tenant_hostname(organization.subdomain)


def _apply_subscription(organization: Organization, form) -> None:
    plan = _selected_plan(form)
    status = sanitize_text(form.get("status") or "", max_length=30)
    if not plan:
        return
    if status not in SUBSCRIPTION_STATUSES:
        abort(400)
    subscription = OrganizationSubscription.query.filter_by(organization_id=organization.id).first()
    if subscription:
        subscription.plan_id = plan.id
        subscription.status = status
        subscription.site_hospedado = form.get("site_hospedado") == "on"
        subscription.provider = subscription.provider or "sandbox"
    else:
        db.session.add(OrganizationSubscription(
            organization_id=organization.id,
            plan_id=plan.id,
            provider="sandbox",
            status=status,
            site_hospedado=form.get("site_hospedado") == "on",
        ))
