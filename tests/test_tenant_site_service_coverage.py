"""Service level checks for tenant site configuration and domain state."""
import json
from unittest.mock import Mock

import pytest
from werkzeug.exceptions import NotFound

from app import create_app
from app.extensions import db
from app.models import Configuracao, Organization, TenantSite
from app.services import tenant_site_service as sites


@pytest.fixture
def site_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        org = Organization(id=1, nome="Loja", slug="loja", subdomain="loja")
        db.session.add_all([
            org,
            Organization(id=2, nome="Desativada", slug="desativada", ativo=False),
            Configuracao(organization_id=1, subtitulo_empresa="Assistência local",
                         telefone="11999990000", whatsapp_publico="5511999990000",
                         endereco="Rua do teste"),
        ])
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_update_site_config_cleans_fields_json_and_domain(site_app, monkeypatch):
    with site_app.app_context():
        site = sites.get_or_create_site(1)
        site.custom_domain_validated = True
        monkeypatch.setattr(sites, "_base_domain", lambda: "example.test")
        validate = Mock(return_value="www.loja.test")
        monkeypatch.setattr(sites, "validate_unique_domain", validate)
        data = {
            "site_title": "  Título  ", "site_subtitle": "Subtítulo",
            "site_description": "Descrição", "primary_color": "#112233",
            "accent_color": "#223344", "logo_url": "https://cdn.test/logo.png",
            "favicon_url": "/favicon.ico", "cover_image": "/cover.png",
            "secondary_color": "#334455", "site_name": "Nome",
            "tagline": "Tagline", "description": "Descrição longa", "story": "História",
            "phone": "11999990000", "whatsapp": "5511999990000", "address": "Rua",
            "hours": "Segunda a sexta", "services_json": [{"name": "Reparo"}],
            "socials_json": {"instagram": "@loja"}, "diferencias_json": "  ",
            "seo_title": "SEO", "seo_description": "Descrição SEO", "seo_image": "/seo.png",
            "custom_domain": " WWW.LOJA.TEST ", "site_enabled": False,
        }
        result = sites.update_site_config(1, data, current_user_id=10)
        db.session.flush()
        assert result.site_enabled is False
        assert result.site_title == "Título"
        assert result.diferencias_json is None
        assert json.loads(result.services_json) == [{"name": "Reparo"}]
        assert json.loads(result.socials_json) == {"instagram": "@loja"}
        assert result.custom_domain == "www.loja.test"
        assert result.custom_domain_validated is False
        validate.assert_called_once_with("www.loja.test", organization_id=1, base_domain="example.test")

        # O mesmo domínio não deve disparar outra validação ou invalidar o DNS.
        result.custom_domain_validated = True
        sites.update_site_config(1, {"custom_domain": "www.loja.test"}, current_user_id=10)
        assert result.custom_domain_validated is True
        validate.assert_called_once()
        sites.update_site_config(1, {"custom_domain": ""}, current_user_id=10)
        assert result.custom_domain is None
        assert result.custom_domain_validated is False


def test_json_helpers_and_public_content_fallbacks(site_app, monkeypatch):
    with site_app.app_context():
        org = db.session.get(Organization, 1)
        site = TenantSite(organization_id=1, services_json='["repair"]', socials_json='1',
                          diferencias_json="not-json")
        # O campo persistido chama diferencias_json no banco/modelo.
        site.diferencias_json = "not-json"
        db.session.add(site)
        db.session.flush()
        cfg = Configuracao.get(org.id)
        assert cfg.subtitulo_empresa == "Assistência local"
        assert sites._json_or_none(None) is None
        assert json.loads(sites._json_or_none({"ok": True})) == {"ok": True}
        assert json.loads(sites._json_or_none([1])) == [1]
        assert sites._json_or_none("  ") is None
        assert sites._parse_json({"already": "parsed"}) == {"already": "parsed"}
        assert sites._parse_json('["already", "parsed"]') == ["already", "parsed"]
        assert sites._parse_json('"scalar"') is None
        assert sites._parse_json("invalid-json") is None

        content = sites.get_site_content(org, site)
        assert content["name"] == "Loja"
        assert content["tagline"] == "loja"
        assert content["phone"] == "11999990000"
        assert content["whatsapp"] == "5511999990000"
        assert content["address"] == "Rua do teste"
        assert content["services"] == ["repair"]
        assert content["socials"] == {}
        assert content["diferenciais"] == []
        assert content["colors"] == {"primary": "#2563eb", "secondary": "#6b7280", "accent": "#6366f1"}
        assert content["seo"]["image"] == ""

        monkeypatch.setattr(sites.Configuracao, "get", Mock(side_effect=RuntimeError("config indisponível")))
        fallback = sites.get_site_content(org, site)
        assert fallback["tagline"] == "loja"
        assert fallback["phone"] == ""
        assert fallback["address"] == ""


def test_custom_domain_state_and_dns_verification(site_app, monkeypatch):
    with site_app.app_context():
        monkeypatch.setattr(sites, "_base_domain", lambda: "example.test")
        monkeypatch.setattr(sites, "validate_unique_domain", lambda value, **_kwargs: value.lower())
        site = sites.set_custom_domain(1, "Shop.Example.org")
        org = db.session.get(Organization, 1)
        assert site.custom_domain == "shop.example.org"
        assert site.custom_domain_validated is False
        assert org.dns_status == "pending"
        assert sites.get_domain_status(1) == "pending"
        site.custom_domain_validated = True
        validate_same = Mock()
        monkeypatch.setattr(sites, "validate_unique_domain", validate_same)
        same_domain = sites.set_custom_domain(1, "SHOP.EXAMPLE.ORG")
        assert same_domain.custom_domain == "shop.example.org"
        assert same_domain.custom_domain_validated is True
        validate_same.assert_not_called()

        verify = Mock(return_value=True)
        monkeypatch.setattr(sites, "verify_tenant_domain", verify)
        assert sites.verify_custom_domain(1) is True
        verify.assert_called_once_with(org, hostname="shop.example.org")
        assert org.dns_status == "active"
        assert sites.get_domain_status(1) == "active"

        org.dns_status = "error"
        assert sites.get_domain_status(1) == "error"
        org.dns_status = "pending"
        assert sites.get_domain_status(1) == "pending"
        assert sites.verify_custom_domain(1) is True

        assert sites.verify_custom_domain(2) is False  # empresa inativa
        assert sites.get_domain_status(999) == "none"
        sites.set_custom_domain(1, "")
        assert sites.get_domain_status(1) == "none"
        assert sites.verify_custom_domain(1) is False


def test_public_host_and_subdomain_updates(site_app, monkeypatch):
    with site_app.app_context():
        site = sites.get_or_create_site(1)
        resolve = Mock(return_value=None)
        monkeypatch.setattr("app.services.domain_resolution.resolve_organization_from_host", resolve)
        assert sites.get_public_site_by_host("unknown.example") == (None, None)
        resolve.assert_called_once_with("unknown.example")

        org = db.session.get(Organization, 1)
        resolve.return_value = org
        public_org, public_site = sites.get_public_site_by_host("loja.example.test")
        assert public_org is org and public_site is site
        site.site_enabled = False
        assert sites.get_public_site_by_host("loja.example.test") == (org, None)

        with pytest.raises(NotFound):
            sites.update_tenant_subdomain(999, "other")
        monkeypatch.setattr(sites, "validate_unique_subdomain", lambda value, **_kwargs: value.lower())
        monkeypatch.setattr(sites, "tenant_hostname", lambda value: f"{value}.example.test")
        org.custom_domain = "loja.example.test"
        updated = sites.update_tenant_subdomain(1, "Nova-Loja")
        assert updated.subdomain == "nova-loja"
        assert updated.custom_domain == "nova-loja.example.test"
        assert updated.dns_status == "pending"
        assert updated.dns_last_error is None
