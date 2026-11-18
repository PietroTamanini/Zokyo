"""Tenant website publication and domain actions keep explicit ownership."""
import io
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import g
from werkzeug.exceptions import Forbidden, NotFound
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import Configuracao, EventoLog, Organization, TenantSite, Usuario
from app.routes import site_config as routes


@pytest.fixture
def setup(tmp_path):
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False, SITES_UPLOAD_FOLDER=str(tmp_path / "sites"))
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="settings-one", subdomain="settings-one"), Organization(id=2, nome="Two", slug="settings-two", subdomain="settings-two")])
        user = Usuario(organization_id=1, nome="Admin", email="site-settings@example.test", nivel="admin", ativo=True)
        user.set_senha("Test-password!123")
        db.session.add_all([user, Configuracao(organization_id=1)])
        db.session.commit()
    client = platform_client(app, "site-settings-csrf")
    yield app, client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, action="", data=None):
    return client.post("/platform/companies/1/settings/site" + ("/" + action if action else ""), data=data or {}, headers={"X-CSRFToken": "site-settings-csrf"})


def test_site_page_publish_preview_toggle_and_unpublish_are_tenant_scoped(setup):
    app, client = setup
    assert client.get("/platform/companies/1/settings/site").status_code == 200
    assert client.get("/platform/companies/1/settings/site/preview").status_code == 302
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, "w") as archive:
        archive.writestr("index.html", "<h1>Synthetic site</h1>")
    contents.seek(0)
    assert post(client, "upload", {"site_bundle": (contents, "site.zip"), "organization_id": "2"}).status_code == 302
    response = client.get("/platform/companies/1/settings/site/preview")
    assert response.status_code == 302
    assert "settings-one" in response.location
    with app.app_context():
        site = TenantSite.query.filter_by(organization_id=1).one()
        assert site.site_bundle_version
        enabled = site.site_enabled
        assert TenantSite.query.filter_by(organization_id=2).count() == 0
    assert post(client, "toggle").status_code == 302
    with app.app_context():
        assert TenantSite.query.filter_by(organization_id=1).one().site_enabled is not enabled
    assert post(client, "unpublish").status_code == 302
    with app.app_context():
        site = TenantSite.query.filter_by(organization_id=1).first()
        assert site is None or not site.site_bundle_version
        assert {row.organization_id for row in EventoLog.query.filter_by(modulo="site_publico").all()} == {1}


@pytest.mark.parametrize("failure", ["missing", "internal"])
def test_invalid_upload_preserves_unpublished_state(setup, monkeypatch, failure):
    app, client = setup
    if failure == "internal":
        monkeypatch.setattr(routes, "publish_bundle", Mock(side_effect=RuntimeError("simulated")))
    assert post(client, "upload").status_code == 302
    with app.app_context():
        site = TenantSite.query.filter_by(organization_id=1).first()
        assert site is None or not site.site_bundle_version


@pytest.mark.parametrize("ok", [False, True])
def test_domain_verification_calls_current_tenant_only(setup, monkeypatch, ok):
    app, client = setup
    verify = Mock(return_value=ok)
    monkeypatch.setattr(routes, "verify_custom_domain", verify)
    assert post(client, "verify", {"organization_id": "2"}).status_code == 302
    verify.assert_called_once_with(1)
    with app.app_context():
        assert EventoLog.query.filter_by(modulo="site_publico").one().organization_id == 1


@pytest.mark.parametrize("failure", [None, routes.TenantSiteError("invalid"), routes.DomainResolutionError("collision")])
def test_subdomain_updates_and_errors_are_controlled(setup, monkeypatch, failure):
    _, client = setup
    update = Mock(side_effect=failure)
    monkeypatch.setattr(routes, "update_tenant_subdomain", update)
    assert post(client, "subdomain", {"subdomain": "new-name"}).status_code == 302
    update.assert_called_once_with(1, "new-name")


@pytest.mark.parametrize("failure", [None, routes.TenantSiteError("invalid domain")])
def test_domain_settings_save_or_rollback(setup, monkeypatch, failure):
    _, client = setup
    update = Mock(side_effect=failure)
    monkeypatch.setattr(routes, "update_site_config", update)
    assert post(client, data={"custom_domain": "business.example.com"}).status_code == 302
    assert update.call_args.args[0] == 1


@pytest.mark.parametrize("function", [routes.salvar, routes.toggle, routes.subdomain, routes.verify])
def test_mutation_requires_explicit_tenant_context(setup, function):
    app, _ = setup
    with app.test_request_context(method="POST"):
        g.organization_id = None
        with pytest.raises(Forbidden):
            function.__wrapped__()


def test_context_helpers_reject_missing_and_inactive_organizations(setup):
    app, _ = setup
    with app.test_request_context():
        g.organization_id = None
        with pytest.raises(Forbidden):
            routes._site_context()
        with pytest.raises(NotFound):
            routes._get_org_or_404(999)


@pytest.mark.parametrize("port,suffix", [(":8765", ":8765"), (":80", ""), ("", "")])
def test_public_url_uses_validated_domain_and_development_port(setup, port, suffix):
    app, _ = setup
    with app.test_request_context(base_url="http://localhost" + port):
        url = routes._public_site_url(SimpleNamespace(subdomain="settings-one"), SimpleNamespace(custom_domain_validated=True, custom_domain="business.example.com"))
        assert url == f"http://business.example.com{suffix}/"


def test_tenant_admin_cannot_use_global_site_routes(setup):
    import time

    app, _ = setup
    with app.app_context():
        user = Usuario.query.filter_by(organization_id=1).one()
        user_id, version = user.id, user.security_version
    client = app.test_client()
    with client.session_transaction() as session:
        session.update(usuario_id=user_id, security_version=version, _last_active=time.time(), _csrf_token="site-settings-csrf")
    assert client.get("/platform/companies/1/settings/site").status_code == 403
    assert post(client, "toggle").status_code == 403
    assert client.get("/platform/companies/1/settings/site/preview").status_code == 403
    assert client.get("/configuracoes/site/").status_code == 302
    with app.app_context():
        assert TenantSite.query.count() == 0


def test_global_site_links_retain_selected_organization_and_require_csrf(setup):
    app, client = setup
    response = client.get("/platform/companies/1/settings/site")
    assert response.status_code == 200
    assert b'/platform/companies/1/settings/site/upload' in response.data
    assert b'/platform/companies/1/settings/site/toggle' in response.data
    assert client.post("/platform/companies/1/settings/site/toggle").status_code == 400
    assert client.get("/platform/companies/999/settings/site").status_code == 404
    assert client.get("/platform/companies/1/settings/site/toggle").status_code == 405
    with app.app_context():
        assert TenantSite.query.filter_by(organization_id=2).count() == 0
