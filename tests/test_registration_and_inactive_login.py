"""Public registration and login preserve platform/tenant account boundaries."""
import pytest
from sqlalchemy import null

from app import create_app
from app.extensions import db
from app.models import Configuracao, EventoLog, Organization, UserSession, Usuario


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr("app.routes.auth.time.sleep", lambda *_: None)
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        db.create_all()
        admin = Usuario(organization_id=null(), nome="Platform", email="platform-signup@example.test", nivel="admin", ativo=True, is_platform_admin=True)
        admin.set_senha("Test-password!123")
        db.session.add(admin)
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["_csrf_token"] = "registration-csrf"
    yield app, client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def registration_data():
    return dict(name="Registered company", slug="registered-company", owner_name="New owner", owner_email="new-owner@example.test", owner_password="Test-password!123", confirm_owner_password="Test-password!123")  # pragma: allowlist secret — credenciais fictícias de teste


def post(client, path, data):
    return client.post(path, data=data, headers={"X-CSRFToken": "registration-csrf"})


def test_registration_creates_tenant_configuration_and_owner_without_platform_access(setup):
    app, client = setup
    assert client.get("/register").status_code == 200
    response = post(client, "/register", registration_data())
    assert response.status_code == 302
    assert response.location.endswith("/login")
    with app.app_context():
        organization = Organization.query.one()
        owner = Usuario.query.filter_by(email="new-owner@example.test").one()
        assert owner.organization_id == organization.id
        assert owner.is_platform_admin is False
        assert owner.check_senha("Test-password!123")
        assert Configuracao.query.filter_by(organization_id=organization.id).count() == 1
        assert organization.dns_status == "manual"


@pytest.mark.parametrize("change", [{"confirm_owner_password": "different"}, {"owner_email": "platform-signup@example.test"}, {"owner_email": "invalid"}, {"owner_name": "a"}, {"custom_domain": "http://invalid/path"}])  # pragma: allowlist secret — valor fictício de teste
def test_invalid_registration_does_not_leave_partial_tenant(setup, change):
    app, client = setup
    response = post(client, "/register", registration_data() | change)
    assert response.status_code == 200
    assert b'value="Test-password!123"' not in response.data
    with app.app_context():
        assert Organization.query.count() == 0
        assert Usuario.query.count() == 1
        assert Configuracao.query.count() == 0


def test_inactive_organization_cannot_create_web_login_session(setup):
    app, client = setup
    with app.app_context():
        organization = Organization(nome="Disabled", slug="disabled-login", ativo=False)
        db.session.add(organization)
        db.session.flush()
        owner = Usuario(organization_id=organization.id, nome="Disabled owner", email="disabled-owner@example.test", nivel="admin", ativo=True)
        owner.set_senha("Test-password!123")
        db.session.add(owner)
        db.session.commit()
    response = post(client, "/login", {"email": "disabled-owner@example.test", "senha": "Test-password!123"})
    assert response.status_code == 200
    with client.session_transaction() as session:
        assert "usuario_id" not in session
        assert "2fa_user_id" not in session
    with app.app_context():
        assert UserSession.query.count() == 0
        assert EventoLog.query.filter_by(tipo="login").count() == 0


def test_disabling_organization_invalidates_pending_second_factor(setup):
    import time

    import pyotp

    from app.services.two_factor import encrypt_secret
    app, client = setup
    secret = pyotp.random_base32()
    with app.app_context():
        organization = Organization(nome="Disabled", slug="disabled-second-factor", ativo=False)
        db.session.add(organization)
        db.session.flush()
        owner = Usuario(organization_id=organization.id, nome="Owner", email="second-factor@example.test", nivel="admin", ativo=True, totp_enabled=True, totp_secret_encrypted=encrypt_secret(secret))
        owner.set_senha("Test-password!123")
        db.session.add(owner)
        db.session.commit()
        user_id = owner.id
    with client.session_transaction() as session:
        session.update({"2fa_user_id": user_id, "2fa_expires": time.time() + 300, "_auth_area": "tenant"})
    response = post(client, "/2fa", {"codigo": pyotp.TOTP(secret).now()})
    assert response.status_code == 302
    assert response.location.endswith("/login")
    with client.session_transaction() as session:
        assert "usuario_id" not in session
        assert "2fa_user_id" not in session
    with app.app_context():
        assert UserSession.query.count() == 0


@pytest.mark.parametrize("domain", ["https://business.example.test/path", "business.example.test:443", "user@business.example.test", "business.example.test/path", "business.example.test?query=1", "business.example.test#fragment"])
def test_registration_rejects_url_components_in_domain(setup, domain):
    app, client = setup
    assert post(client, "/register", registration_data() | {"custom_domain": domain}).status_code == 200
    with app.app_context():
        assert Organization.query.count() == 0


def test_site_domain_is_canonical_and_equivalent_edit_preserves_validation(setup):
    from app.services.domain_resolution import resolve_organization_from_host
    from app.services.tenant_site_service import set_custom_domain, update_site_config
    app, client = setup
    assert post(client, "/register", registration_data()).status_code == 302
    with app.app_context():
        organization = Organization.query.one()
        site = set_custom_domain(organization.id, " Business.Example.Test. ")
        assert site.custom_domain == "business.example.test"
        site.custom_domain_validated = True
        organization.dns_status = "active"
        db.session.commit()
        assert resolve_organization_from_host("business.example.test").id == organization.id
        update_site_config(organization.id, {"custom_domain": "BUSINESS.EXAMPLE.TEST."}, current_user_id=Usuario.query.filter_by(organization_id=organization.id).one().id)
        assert site.custom_domain_validated is True
        set_custom_domain(organization.id, "BUSINESS.EXAMPLE.TEST.")
        assert site.custom_domain_validated is True
        assert organization.dns_status == "active"
