"""Casos de borda dos resolvers públicos e dos guards de rotas."""
import inspect
from types import SimpleNamespace

import pytest
from flask import g
from test_completion_routes import env as env
from werkzeug.exceptions import Forbidden, NotFound

from app.extensions import db
from app.models import Organization, Usuario
from app.routes import client_api, configuracoes, platform, public_site, public_tracking


def test_raw_token_ignores_non_object_json_on_read(env):
    app, _, _ = env
    response = app.test_client().get("/api/v1/client", json=[1])
    assert response.status_code == 401


@pytest.mark.parametrize("configured,expected", [("bad", None), ("99999", None), ("1", 1)])
def test_public_tenant_config_is_validated(env, configured, expected):
    app, _, _ = env
    app.config["PUBLIC_SITE_ORGANIZATION_ID"] = configured
    with app.test_request_context("/"):
        assert client_api._public_organization_id({}) == expected


def test_public_tenant_rejects_unknown_slug_and_host_mismatch(env):
    app, _, _ = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="public-other"))
        db.session.commit()
    with app.test_request_context("/"):
        assert client_api._public_organization_id({"organization": "missing"}) is None
        g.organization_id = 1
        assert client_api._public_organization_id({}) == 1
        assert client_api._public_organization_id({"organization": "public-other"}) is None
        assert client_api._public_organization_id({"organization": "teste"}) == 1
    app.testing = False
    with app.test_request_context("/"):
        assert client_api._public_organization_id({}) is None


def test_public_tenant_production_slug_requires_valid_matching_config(env):
    app, _, _ = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Empresa pública", slug="public-other", ativo=True))
        db.session.commit()
    app.testing = False
    with app.test_request_context("/"):
        app.config["PUBLIC_SITE_ORGANIZATION_ID"] = None
        assert client_api._public_organization_id({"organization": "public-other"}) is None
        app.config["PUBLIC_SITE_ORGANIZATION_ID"] = "nao-numerico"
        assert client_api._public_organization_id({"organization": "public-other"}) is None
        app.config["PUBLIC_SITE_ORGANIZATION_ID"] = "1"
        assert client_api._public_organization_id({"organization": "public-other"}) is None


def test_public_helpers_and_defensive_json_contract(env):
    app, _, _ = env
    assert client_api._cliente_primeiro_nome("  ") == "Cliente"
    with app.test_request_context("/api/public/os-consulta", method="POST", json=[1]):
        response = inspect.unwrap(client_api.consulta_os_publica)()
        assert response.status_code == 400
        assert response.headers["Cache-Control"] == "no-store"
    assert app.test_client().options("/api/public/os-consulta").status_code == 204


def test_public_disabled_sites_return_not_found(env, monkeypatch):
    app, _, _ = env
    organization = SimpleNamespace(id=1)
    with app.test_request_context("/"):
        monkeypatch.setattr(public_site, "get_public_site_by_host", lambda _: (organization, None))
        response = public_site.index()
        assert response.status_code == 302
        assert response.location.endswith("/login")
        monkeypatch.setattr(
            public_site,
            "get_public_site_by_host",
            lambda _: (organization, SimpleNamespace(site_mode="builder", site_bundle_version=None)),
        )
        response = public_site.index()
        assert response.status_code == 302
        assert response.location.endswith("/login")
        monkeypatch.setattr(
            public_site,
            "get_public_site_by_host",
            lambda _: (organization, SimpleNamespace(site_mode="upload", site_bundle_version=None)),
        )
        response = public_site.index()
        assert response.status_code == 302
        assert response.location.endswith("/login")
        monkeypatch.setattr(
            public_site,
            "get_public_site_by_host",
            lambda _: (organization, SimpleNamespace(
                site_mode="upload", site_bundle_version="missing", site_bundle_entrypoint="index.html"
            )),
        )
        monkeypatch.setattr(public_site, "send_bundle_file", lambda *_: None)
        with pytest.raises(NotFound):
            public_site.index()
        monkeypatch.setattr(public_tracking, "get_public_site_by_host", lambda _: (organization, None))
        with pytest.raises(NotFound):
            public_tracking.index()
        monkeypatch.setattr(public_site, "get_public_site_by_host", lambda _: (organization, SimpleNamespace(site_mode="builder")))
        with pytest.raises(NotFound):
            public_site.sitemap()


def test_platform_subscription_guard_and_success_payload(env):
    app, client, _ = env
    with app.test_request_context("/platform/subscription"):
        body, code = platform.tenant_subscription()
        assert code == 401 and "erro" in body.json
    with app.app_context():
        from app.models import OrganizationSubscription, Plan
        plan = Plan(nome="Teste", code="completion", ativo=True)
        db.session.add(plan)
        db.session.flush()
        db.session.add(OrganizationSubscription(organization_id=1, plan_id=plan.id, status="active"))
        db.session.commit()
    response = client.get("/platform/subscription")
    assert response.status_code == 200 and response.json["subscription"]["status"] == "active"
    for handler in (platform.subscription_checkout, platform.subscription_cancel):
        with app.test_request_context("/platform/subscription", method="POST"):
            with pytest.raises(Forbidden):
                handler()


def test_configuration_entry_selects_company_for_global_operator(env):
    from sqlalchemy import null

    app, _, _ = env
    with app.test_request_context("/configuracoes"):
        g.current_user = Usuario(organization_id=null(), nivel="admin", is_platform_admin=True, ativo=True)
        # Um objeto persistido armazena NULL como None.
        g.current_user.organization_id = None
        assert configuracoes._configuration_entry().location.endswith("/platform/companies")


def test_public_production_headers_do_not_add_development_noindex(env):
    from flask import Response

    app, _, _ = env
    app.testing = False
    app.debug = False
    with app.app_context():
        response = public_site.prevent_development_indexing(Response("published"))
        assert "X-Robots-Tag" not in response.headers
