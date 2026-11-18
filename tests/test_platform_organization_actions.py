"""Global company actions preserve passwords, plan validity, and session revocation."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import EventoLog, Organization, OrganizationSubscription, Plan, UserSession, Usuario


@pytest.fixture
def setup(monkeypatch):
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False, REQUIRE_ADMIN_2FA=False)
    delivery = Mock(return_value={"sucesso": True})
    monkeypatch.setattr("app.admin.organizations.send_initial_credentials", delivery)
    monkeypatch.setattr("app.admin.organizations.temporary_password", lambda: "Synthetic-password!123")  # pragma: allowlist secret — senha fictícia
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Keep name", slug="admin-actions", subdomain="admin-actions", ativo=True))
        user = Usuario(organization_id=1, nome="Owner", email="owner-actions@example.test", nivel="admin", ativo=True)
        user.set_senha("Original-password!123")
        db.session.add_all([user, Plan(id=1, code="active-actions", nome="Active", ativo=True), Plan(id=2, code="inactive-actions", nome="Inactive", ativo=False)])
        db.session.commit()
        user_id = user.id
    client = platform_client(app, "organization-actions-csrf")
    yield app, client, user_id, delivery
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, path, data=None):
    return client.post(path, data=data or {}, headers={"X-CSRFToken": "organization-actions-csrf"})


def company_data(**kwargs):
    return dict(name="New company", slug="new-admin-company", owner_name="New owner", owner_email="new-admin-owner@example.test", active="on") | kwargs


@pytest.mark.parametrize("plan_id", ["999", "2", "invalid", "-1", str(10**100)])
def test_company_creation_rejects_unavailable_or_invalid_plan(setup, plan_id):
    app, client, _, delivery = setup
    response = post(client, "/platform/organizations", company_data(plan_id=plan_id))
    assert response.status_code == 400
    delivery.assert_not_called()
    with app.app_context():
        assert Organization.query.count() == 1
        assert Usuario.query.filter_by(organization_id=1).count() == 1


@pytest.mark.parametrize("provided,delivered", [(True, True), (False, False)])
def test_company_creation_preserves_exact_provided_password_and_delivery_result(setup, provided, delivered):
    app, client, _, delivery = setup
    delivery.return_value = {"sucesso": delivered}
    password = " Exact-password!123 " if provided else "Synthetic-password!123"  # pragma: allowlist secret — senhas fictícias
    data = company_data(plan_id="1", custom_domain="new-business.example.test")
    if provided:
        data["owner_password"] = password
    assert post(client, "/platform/organizations", data).status_code == 302
    with app.app_context():
        user = Usuario.query.filter_by(email="new-admin-owner@example.test").one()
        assert user.check_senha(password)
        assert user.organization_id != 1
        assert user.is_platform_admin is False
    assert delivery.call_args.args[2] == password
    assert password not in client.get("/platform/companies").get_data(as_text=True)


@pytest.mark.parametrize("change", [{"owner_name": "a"}, {"owner_email": "invalid"}, {"owner_email": "owner-actions@example.test"}, {"owner_password": "weak"}])  # pragma: allowlist secret — somente senha fictícia da fixture
def test_invalid_admin_does_not_change_existing_accounts(setup, change):
    app, client, _, delivery = setup
    data = dict(owner_name="New admin", owner_email="another-admin@example.test", owner_password="Valid-password!123") | change  # pragma: allowlist secret — senha fictícia
    assert post(client, "/platform/organizations/1/admins", data).status_code == 302
    delivery.assert_not_called()
    with app.app_context():
        assert Usuario.query.filter_by(organization_id=1).count() == 1


@pytest.mark.parametrize("provided,delivered", [(True, True), (False, False)])
def test_new_admin_preserves_password_and_handles_delivery_failure(setup, provided, delivered):
    app, client, _, delivery = setup
    delivery.return_value = {"sucesso": delivered}
    data = dict(owner_name="New admin", owner_email="another-admin@example.test")
    password = " Exact-password!123 " if provided else "Synthetic-password!123"  # pragma: allowlist secret — senhas fictícias
    if provided:
        data["owner_password"] = password
    assert post(client, "/platform/organizations/1/admins", data).status_code == 302
    with app.app_context():
        user = Usuario.query.filter_by(email="another-admin@example.test").one()
        assert user.organization_id == 1
        assert user.nivel == "admin"
        assert user.check_senha(password)
    assert delivery.call_args.args[2] == password


@pytest.mark.parametrize("delivered", [False, True])
def test_reset_revokes_sessions_and_preserves_other_users(setup, delivered):
    app, client, user_id, delivery = setup
    delivery.return_value = {"sucesso": delivered}
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        old_version = user.security_version
        record = UserSession(organization_id=1, user_id=user_id, token_hash="a" * 64, security_version=old_version, expires_at=datetime.now(timezone.utc) + timedelta(days=1))
        db.session.add(record)
        db.session.commit()
    response = post(client, f"/platform/users/{user_id}/reset-password")
    assert response.status_code == 302
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        assert user.security_version > old_version
        assert not user.check_senha("Original-password!123")
        assert user.check_senha("Synthetic-password!123")
        assert UserSession.query.one().revoked_at is not None
        assert Usuario.query.filter_by(is_platform_admin=True).one().security_version == 1
        event = EventoLog.query.filter_by(tipo="seguranca", modulo="usuarios").one()
        assert event.organization_id == 1
        assert event.usuario_id == Usuario.query.filter_by(is_platform_admin=True).one().id
        assert "sessoes_revogadas=1" in event.descricao
        assert "Synthetic-password!123" not in event.operacao + event.descricao
    assert delivery.call_count == 1


@pytest.mark.parametrize("change", [{"organization_domain": "https://invalid/path"}, {"custom_domain": "invalid/path"}])
def test_invalid_domain_rolls_back_name_change(setup, change):
    app, client, _, _ = setup
    assert post(client, "/platform/organizations/1", dict(name="Changed", active="on") | change).status_code == 302
    with app.app_context():
        assert db.session.get(Organization, 1).nome == "Keep name"


@pytest.mark.parametrize("plan_id,status", [("1", "invalid"), ("2", "active"), ("999", "active"), ("invalid", "active"), (str(10**100), "active")])
def test_invalid_subscription_change_is_rejected_without_mutation(setup, plan_id, status):
    app, client, _, _ = setup
    assert post(client, "/platform/organizations/1", dict(name="Changed", active="on", plan_id=plan_id, status=status)).status_code == 400
    with app.app_context():
        assert db.session.get(Organization, 1).nome == "Keep name"
        assert OrganizationSubscription.query.count() == 0


def test_subscription_create_update_and_dns_use_selected_company(setup, monkeypatch):
    app, client, _, _ = setup
    sync = Mock(return_value=True)
    monkeypatch.setattr("app.admin.organizations.sync_tenant_dns", sync)
    data = dict(name="Updated", active="on", plan_id="1", status="active", site_hospedado="on", organization_domain="", sync_dns="on")
    assert post(client, "/platform/organizations/1", data).status_code == 302
    with app.app_context():
        subscription = OrganizationSubscription.query.one()
        assert subscription.organization_id == 1
        assert subscription.status == "active"
        assert subscription.site_hospedado is True
        subscription.provider = ""
        db.session.commit()
    assert post(client, "/platform/organizations/1", data | {"status": "suspended"}).status_code == 302
    assert post(client, "/platform/organizations/1/dns").status_code == 302
    assert sync.call_count == 3
    with app.app_context():
        assert OrganizationSubscription.query.one().provider == "sandbox"
        assert OrganizationSubscription.query.one().status == "suspended"


def test_tenant_reset_endpoint_cannot_reset_global_account(setup):
    app, client, _, delivery = setup
    with app.app_context():
        global_id = Usuario.query.filter_by(is_platform_admin=True).one().id
    assert post(client, f"/platform/users/{global_id}/reset-password").status_code == 404
    delivery.assert_not_called()


@pytest.mark.parametrize("resource", ["organizations", "users"])
def test_oversized_route_identifier_returns_not_found_without_database_error(setup, resource):
    _, client, _, delivery = setup
    path = f"/platform/{resource}/{10**100}" + ("/reset-password" if resource == "users" else "")
    assert post(client, path).status_code == 404
    delivery.assert_not_called()
