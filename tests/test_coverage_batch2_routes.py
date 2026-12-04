"""Batch 2: contratos de rotas (webhook WhatsApp, importação, configurações e plataforma)."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from requests.exceptions import RequestException
from werkzeug.exceptions import Forbidden
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import (
    EventoLog,
    MessageTemplate,
    Notification,
    Organization,
    OrganizationSubscription,
    Plan,
    Usuario,
)
from app.utils import whatsapp as wa

CSRF = "batch2-csrf"


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name in ("WHATSAPP_CLOUD_API_TOKEN", "WHATSAPP_CLOUD_PHONE_NUMBER_ID", "WHATSAPP_CLOUD_API_VERSION",
                 "WHATSAPP_CLOUD_TEMPLATES", "WHATSAPP_APP_SECRET"):
        monkeypatch.delenv(name, raising=False)
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False, REQUIRE_ADMIN_2FA=False)
    app.instance_path = str(tmp_path)
    with app.app_context():
        db.create_all()
        db.session.add_all([
            Organization(id=1, nome="Org Um", slug="batch2-um", subdomain="batch2-um", ativo=True),
            Organization(id=2, nome="Org Dois", slug="batch2-dois", subdomain="batch2-dois", ativo=True),
        ])
        admin = Usuario(id=10, organization_id=1, nome="Admin Um", email="admin-b2@example.test", nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        db.session.add(admin)
        db.session.commit()
    platform = platform_client(app, CSRF)
    yield SimpleNamespace(app=app, platform=platform, tmp_path=tmp_path)
    with app.app_context():
        db.session.remove()
        db.drop_all()


def tenant_client(app, user_id=10, nivel="admin"):
    client = app.test_client()
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel=nivel, perfil=nivel, usuario_nome="Tenant",
                     _last_active=9999999999, _csrf_token=CSRF, security_version=1)
    return client


def post(client, path, **kwargs):
    headers = kwargs.pop("headers", {}) | {"X-CSRFToken": CSRF}
    return client.post(path, headers=headers, **kwargs)


# --------------------------------------------------------------------------- WhatsApp webhook

def _signed(client, payload, secret="meta-secret"):  # pragma: allowlist secret
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/whatsapp/webhook", data=raw, content_type="application/json",
                       headers={"X-Hub-Signature-256": signature})


def test_whatsapp_webhook_rejects_malformed_events_and_skips_invalid_statuses(env, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "meta-secret")
    client = env.app.test_client()
    with env.app.app_context():
        db.session.add(Notification(id=1, organization_id=1, channel="whatsapp", event_type="os_pronta",
                                    recipient="5511999999999", payload={"message": "x"},
                                    idempotency_key="batch2-webhook", status="sent",
                                    provider_message_id="wamid.1", provider_phone_number_id="123",
                                    delivery_status="sent"))
        db.session.commit()

    oversized = client.post("/api/whatsapp/webhook", data=b"x" * (1024 * 1024 + 1),
                            content_type="application/json")
    assert oversized.status_code == 413
    assert _signed(client, {"object": "page"}).status_code == 400
    assert _signed(client, b"[1, 2]").status_code == 400
    assert _signed(client, {"object": "whatsapp_business_account", "entry": {"bad": 1}}).status_code == 400

    statuses = [
        "not-a-dict",
        {"id": "", "status": "read"},
        {"id": "wamid.1", "status": "unknown"},
        {"id": "wamid.1", "status": "read", "timestamp": "not-int"},
        {"id": "wamid.1", "status": "read"},
    ]
    payload = {"object": "whatsapp_business_account", "entry": [
        "not-a-dict",
        {"changes": "not-a-list"},
        {"changes": ["not-a-dict", {"value": "not-a-dict"},
                     {"value": {"metadata": {"phone_number_id": ""}, "statuses": []}},
                     {"value": {"metadata": {"phone_number_id": "123"}, "statuses": "bad"}},
                     {"value": {"metadata": {"phone_number_id": "123"}, "statuses": statuses}}]},
    ]}
    response = _signed(client, payload)
    assert response.status_code == 200
    with env.app.app_context():
        item = db.session.get(Notification, 1, execution_options={"include_all_tenants": True})
        # Nenhum status inválido pode promover a entrega.
        assert item.delivery_status == "sent"


# --------------------------------------------------------------------------- WhatsApp utils

def test_cloud_template_validates_context_and_mapping(monkeypatch):
    with pytest.raises(ValueError):
        wa.cloud_template("os_pronta", ["not", "dict"])
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", "[]")
    with pytest.raises(ValueError):
        wa.cloud_template("os_pronta", {})
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", json.dumps({"os_pronta": "texto"}))
    with pytest.raises(ValueError):
        wa.cloud_template("os_pronta", {})
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", json.dumps({"connection_test": {"name": "hello_world"}}))
    assert wa.cloud_template("connection_test", {}) == {"name": "hello_world", "language": {"code": "pt_BR"}}


def _configure_cloud(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "token")
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "123")
    monkeypatch.setenv("WHATSAPP_CLOUD_API_VERSION", "v19.0")


def test_send_cloud_api_handles_non_json_error_body(monkeypatch):
    _configure_cloud(monkeypatch)
    response = Mock(status_code=503)
    response.json.side_effect = ValueError("html")
    monkeypatch.setattr(wa.requests, "post", Mock(return_value=response))
    result = wa.enviar_whatsapp("11999999999", "Olá")
    assert result["sucesso"] is False
    assert result["error_code"] is None
    assert result["retryable"] is True
    assert result["erro"].endswith("HTTP 503.")


def test_enviar_whatsapp_rejects_invalid_message_without_network(monkeypatch):
    _configure_cloud(monkeypatch)
    post_mock = Mock()
    monkeypatch.setattr(wa.requests, "post", post_mock)
    assert wa.enviar_whatsapp("11999999999", None)["erro"] == "Mensagem inválida."
    assert wa.enviar_whatsapp("11999999999", "   ")["modo"] == "invalido"
    assert wa.enviar_whatsapp("11999999999", "x" * 4097)["modo"] == "invalido"
    post_mock.assert_not_called()


def test_check_cloud_connection_paths(monkeypatch):
    assert wa.check_cloud_connection()["ok"] is False
    _configure_cloud(monkeypatch)
    get = Mock(return_value=Mock(status_code=401))
    monkeypatch.setattr(wa.requests, "get", get)
    assert "HTTP 401" in wa.check_cloud_connection()["erro"]
    get.return_value = Mock(status_code=200, json=Mock(return_value={"id": "999"}))
    assert "não corresponde" in wa.check_cloud_connection()["erro"]
    get.return_value = Mock(status_code=200, json=Mock(return_value={"id": "123"}))
    assert wa.check_cloud_connection()["ok"] is True
    get.side_effect = RequestException("offline")
    assert wa.check_cloud_connection() == {"ok": False, "erro": "Não foi possível consultar a Meta."}
    assert get.call_args.kwargs["allow_redirects"] is False


# --------------------------------------------------------------------------- Importação

def test_import_routes_require_target_and_redirect_pages(env):
    client = env.platform
    assert post(client, "/api/importacao/bancos/upload", data={}).status_code == 400
    assert client.get("/api/importacao/bancos/mapping").status_code == 400
    assert post(client, "/api/importacao/bancos/commit", json={"confirm": True}).status_code == 400
    with_org = client.get("/importacao/bancos?organization_id=1")
    assert with_org.status_code == 302 and with_org.location.endswith("/platform/companies/1/settings/importacao")
    assert client.get("/importacao/bancos").location.endswith("/platform/companies")
    assert client.get("/importacao/antigo/caminho").location.endswith("/importacao/bancos")


def test_import_logs_tolerate_corrupt_files_and_cap_results(env):
    folder = env.tmp_path / "import_logs"
    folder.mkdir()
    (folder / "external_import_zz_bad.json").write_text("{corrompido", encoding="utf-8")
    (folder / "external_import_zy_list.json").write_text("[1, 2]", encoding="utf-8")
    for index in range(55):
        (folder / f"external_import_{index:03d}.json").write_text(
            json.dumps({"database_path": "/segredo", "created": index}), encoding="utf-8")
    response = env.platform.get("/api/importacao/bancos/logs")
    assert response.status_code == 200
    logs = response.json["logs"]
    assert len(logs) == 50
    assert logs[0]["payload"] == {"erro": "Log inválido", "source_type": "firebird"}
    assert logs[1]["payload"] == [1, 2]
    assert all("database_path" not in item["payload"] for item in logs[2:])
    invalid = env.platform.get("/api/importacao/bancos/logs?organization_id=abc")
    assert invalid.status_code == 400


def test_import_commit_survives_temporary_file_cleanup_failure(env, monkeypatch):
    importer = Mock()
    importer.test_connection.return_value = {"success": True}
    importer.preview.return_value = {"success": True}
    importer.commit.return_value = {"success": True, "created": {"clientes": 1}}
    monkeypatch.setattr("app.routes.importacao._importer", Mock(return_value=importer))
    monkeypatch.setattr("app.routes.importacao.delete_import_file", Mock(side_effect=OSError("busy")))
    payload = {"organization_id": 1, "database_type": "postgresql", "host": "db.local", "port": "5432",
               "database": "legado"}
    assert post(env.platform, "/api/importacao/bancos/test", json=payload).status_code == 200
    assert post(env.platform, "/api/importacao/bancos/preview", json=payload).status_code == 200
    response = post(env.platform, "/api/importacao/bancos/commit", json=payload | {"confirm": True})
    assert response.status_code == 200, response.json
    assert response.json["created"] == {"clientes": 1}
    assert importer.commit.call_args.kwargs["admin_user"] == "sweep-platform@example.test"


# --------------------------------------------------------------------------- Configurações

def test_configuration_entry_routes_redirect_by_actor(env):
    assert env.platform.get("/configuracoes").location == "/platform"
    assert env.platform.get("/configuracoes/notificacoes").location == "/platform"
    assert post(env.platform, "/configuracoes/salvar", data={"nome_empresa": "X"}).location == "/platform"
    tenant = tenant_client(env.app)
    assert tenant.get("/configuracoes").location == "/emitente"
    assert tenant.get("/configuracoes", follow_redirects=True).status_code == 200
    anonymous = env.app.test_client().get("/configuracoes")
    assert anonymous.status_code == 302 and "/login" in anonymous.location


def test_company_admin_edits_only_own_profile(env):
    from app.models import Configuracao

    with env.app.app_context():
        Configuracao.get(2).nome_empresa = "Outra empresa"
        viewer_user = Usuario(
            organization_id=1, nome="Consulta", email="consulta-b2@example.test",
            nivel="consulta", ativo=True, senha_hash="unused",
        )
        db.session.add(viewer_user)
        db.session.commit()
        viewer_id = viewer_user.id

    tenant = tenant_client(env.app)
    assert b"Dados da empresa" in tenant.get("/app").data
    response = post(tenant, "/configuracoes/salvar", data={
        "nome_empresa": "Novo nome", "organization_id": 2,
    })
    assert response.status_code == 302
    assert response.location == "/emitente"
    assert b"Novo nome" in tenant.get(response.location).data
    assert tenant.get("/platform/companies/2/settings").status_code == 404

    viewer = tenant_client(env.app, user_id=viewer_id, nivel="consulta")
    assert b"Dados da empresa" not in viewer.get("/app").data
    assert viewer.get("/emitente").status_code in (302, 403)
    assert post(viewer, "/configuracoes/salvar", data={"nome_empresa": "Bloqueado"}).status_code in (302, 403)
    with env.app.app_context():
        assert Configuracao.get(1).nome_empresa == "Novo nome"
        assert Configuracao.get(2).nome_empresa == "Outra empresa"


def test_company_logo_accepts_image_upload_and_keeps_current_logo_on_other_edits(env, monkeypatch):
    from PIL import Image

    from app.models import Configuracao

    tenant = tenant_client(env.app)
    form = tenant.get("/emitente").data
    assert b'enctype="multipart/form-data"' in form
    assert b'type="file" name="logo"' in form
    assert b'name="logo_url"' not in form
    image = io.BytesIO()
    source = Image.new("RGB", (80, 40), "blue")
    exif = source.getexif()
    exif[270] = "private-image-description"
    source.save(image, format="JPEG", exif=exif)
    image.seek(0)
    post(tenant, "/configuracoes/salvar", data={"nome_empresa": "Marca", "logo": (image, "marca.jpg")})
    with env.app.app_context():
        url = Configuracao.get(1).logo_url
        assert url.startswith("/logos-empresa/1/")
    served = env.app.test_client().get(url)
    assert served.status_code == 200 and served.mimetype == "image/png"
    with Image.open(io.BytesIO(served.data)) as logo:
        assert logo.size == (80, 40)
        assert not logo.getexif()
    assert b"private-image-description" not in served.data
    assert env.app.test_client().get("/logos-empresa/1/" + "a" * 64 + ".png").status_code == 404

    def disk_failure(*args):
        raise OSError("fixture storage failure")

    with monkeypatch.context() as patch:
        patch.setattr("app.routes.configuracoes.save_company_logo", disk_failure)
        failed = post(tenant, "/configuracoes/salvar", data={
            "nome_empresa": "Não gravar", "logo": (io.BytesIO(b"fixture"), "marca.jpg"),
        })
        assert failed.status_code == 302
    with env.app.app_context():
        assert Configuracao.get(1).nome_empresa == "Marca"

    for rejected in (
        {"logo_url": "https://example.test/marca.png"},
        {"logo": (io.BytesIO(b"<svg/>"), "marca.png", "image/png")},
    ):
        post(tenant, "/configuracoes/salvar", data={"nome_empresa": "Inválido", **rejected})
        with env.app.app_context():
            assert Configuracao.get(1).nome_empresa == "Marca"
            assert Configuracao.get(1).logo_url == url
    post(tenant, "/configuracoes/salvar", data={"nome_empresa": "Nome atualizado"})
    with env.app.app_context():
        assert Configuracao.get(1).nome_empresa == "Nome atualizado"
        assert Configuracao.get(1).logo_url == url


def test_configuration_entry_fails_closed_without_session_guard(env):
    from flask import g

    from app.routes.configuracoes import _configuration_entry, index
    with env.app.test_request_context("/configuracoes"):
        g.current_user = None
        assert "/login" in _configuration_entry().location
        assert "/login" in index().location
        g.current_user = SimpleNamespace(ativo=True, nivel="admin", organization_id=None,
                                         is_platform_admin=False, email="orfao@example.test")
        with pytest.raises(Forbidden):
            _configuration_entry()


def test_platform_settings_validation_errors_keep_configuration(env):
    from app.models import Configuracao
    base = "/platform/companies/1/settings"
    cases = [
        (f"{base}/save", {"nome_empresa": "Empresa", "dias_vencimento": "0"}),
        (f"{base}/save", {"nome_empresa": "Empresa", "whatsapp_publico": "123"}),
        (f"{base}/dashboard", {"meta_receita_mensal": "-1"}),
        (f"{base}/os-options", {"status_key[]": ["a", "a"], "status_label[]": ["A", "A2"]}),
        (f"{base}/os-options", {"priority_key[]": ["alta"], "priority_label[]": ["Alta"]}),
        (f"{base}/os-options", {"priority_key[]": ["alta"], "priority_label[]": ["Alta"],
                                "attendance_key[]": ["balcao"], "attendance_label[]": ["Balcão"]}),
    ]
    for path, data in cases:
        response = post(env.platform, path, data=data)
        assert response.status_code == 302
        assert response.location.endswith(base)
    with env.app.app_context():
        cfg = Configuracao.get(1)
        assert cfg.dias_vencimento in (None, 30)
        assert cfg.whatsapp_publico is None
        assert float(cfg.meta_receita_mensal or 0) == 0
    missing = post(env.platform, f"{base}/notifications/999/retry")
    assert missing.status_code == 404


def test_whatsapp_test_and_message_template_validation(env, monkeypatch):
    assert post(env.platform, "/api/whatsapp/teste", json=[1]).status_code == 400
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", "[]")
    assert post(env.platform, "/api/whatsapp/teste", json={"numero": "11999999999"}).status_code == 400
    assert post(env.platform, "/api/message-templates", json={"organization_id": "abc"}).status_code == 400
    invalid_channel = post(env.platform, "/api/message-templates",
                           json={"organization_id": 1, "event_type": "os_pronta", "channel": "sms", "body": "Oi"})
    assert invalid_channel.status_code == 400
    with env.app.app_context():
        assert MessageTemplate.query.execution_options(include_all_tenants=True).count() == 0


def test_site_settings_url_uses_platform_workspace(env):
    from flask import g

    from app.routes.site_config import _site_settings_url
    with env.app.test_request_context("/"):
        g.platform_settings_organization_id = 2
        assert _site_settings_url("preview") == "/platform/companies/2/settings/site/preview"
        assert _site_settings_url("toggle") == "/platform/companies/2/settings/site/toggle"


def test_usuarios_organization_helper_fails_closed(env):
    from flask import g

    from app.routes.usuarios import _organization_id
    with env.app.test_request_context("/"):
        g.organization_id = None
        g.current_user = None
        assert _organization_id() == -1
        g.current_user = SimpleNamespace(organization_id=None)
        assert _organization_id() is None


# --------------------------------------------------------------------------- Plataforma

def test_platform_index_filters_and_audit_org_filter(env):
    client = env.platform
    assert client.get("/platform?view=invalida").status_code == 200
    for query in ("q=dois", "status=inactive_company", "status=dns_pending", "status=active"):
        assert client.get(f"/platform/companies?{query}").status_code == 200
    assert client.get("/platform/dashboard").status_code == 200
    assert client.get("/platform/subscriptions").status_code == 200
    assert client.get("/platform/audit?organization_id=abc").status_code == 200
    assert client.get("/platform/settings/domain").location.endswith("/platform?view=domains")
    invalid = post(client, "/platform/settings/domain", data={"base_domain": "http://bad/"})
    assert invalid.location.endswith("/platform?view=domains")


def test_platform_privacy_clients_search(env):
    from app.models import Cliente
    with env.app.app_context():
        db.session.add(Cliente(id=5, organization_id=1, nome="Maria Busca"))
        db.session.commit()
    assert env.platform.get("/platform/companies/1/settings/privacy/clients?q=5").status_code == 200
    assert env.platform.get("/platform/companies/1/settings/privacy/clients?q=Maria").status_code == 200


def test_platform_site_actions(env, monkeypatch):
    from app.services.tenant_site_bundle import SiteBundleError
    monkeypatch.setattr("app.routes.platform.verify_custom_domain", Mock(side_effect=[True, False]))
    for _ in range(2):
        response = post(env.platform, "/platform/organizations/1/site-domain/verify")
        assert response.location.endswith("/platform?view=company&organization_id=1")
    assert post(env.platform, "/platform/organizations/999/site/upload").status_code == 404
    monkeypatch.setattr("app.routes.platform.publish_bundle", Mock(side_effect=SiteBundleError("ZIP inválido")))
    assert post(env.platform, "/platform/organizations/1/site/upload").status_code == 302
    monkeypatch.setattr("app.routes.platform.publish_bundle", Mock(side_effect=RuntimeError("disk")))
    assert post(env.platform, "/platform/organizations/1/site/upload").status_code == 302
    monkeypatch.setattr("app.routes.platform.publish_bundle",
                        Mock(return_value={"files": 1, "size_bytes": 10, "version": "v1"}))
    assert post(env.platform, "/platform/organizations/1/site/upload").status_code == 302
    assert post(env.platform, "/platform/organizations/999/site/unpublish").status_code == 404
    assert post(env.platform, "/platform/organizations/1/site/unpublish").status_code == 302
    with env.app.app_context():
        actions = [e.operacao for e in EventoLog.query.execution_options(include_all_tenants=True)
                   .filter_by(modulo="site_publico").all()]
    assert "Site publicado pelo super admin" in actions
    assert "Site despublicado pelo super admin" in actions
    assert actions.count("Verificacao de dominio executada pelo super admin") == 2


def test_platform_plan_update_and_delete_errors(env):
    with env.app.app_context():
        db.session.add(Plan(id=7, code="em-uso", nome="Em uso", ativo=True))
        db.session.add(OrganizationSubscription(organization_id=1, plan_id=7, status="active"))
        db.session.commit()
    assert post(env.platform, "/platform/plans/999", data={"nome": "X"}).status_code == 302
    assert post(env.platform, "/platform/plans/7", data={"nome": "", "code": ""}).status_code == 302
    assert post(env.platform, "/platform/plans/999/delete").status_code == 302
    assert post(env.platform, "/platform/plans/7/delete").status_code == 302
    with env.app.app_context():
        assert db.session.get(Plan, 7).nome == "Em uso"


def test_tenant_subscription_endpoints(env, monkeypatch):
    from app.services.asaas_subscriptions import AsaasSubscriptionError
    anonymous = env.app.test_client()
    assert anonymous.get("/platform/subscription").status_code in (302, 401)
    tenant = tenant_client(env.app)
    with env.app.app_context():
        db.session.add(Plan(id=3, code="basico", nome="Básico", ativo=True))
        db.session.commit()
    no_subscription = tenant.get("/platform/subscription")
    assert no_subscription.status_code == 200 and no_subscription.json["subscription"] is None

    operator = Usuario(organization_id=1, nome="Op", email="op-b2@example.test", nivel="operacional", ativo=True)
    with env.app.app_context():
        operator.set_senha("Senha!123")
        db.session.add(operator)
        db.session.commit()
        operator_id = operator.id
    assert post(tenant_client(env.app, operator_id, "operacional"), "/platform/subscription/checkout", data={}).status_code == 403
    assert post(tenant, "/platform/subscription/checkout", data={"plan_id": "999"}).status_code == 400
    assert post(tenant, "/platform/subscription/checkout", data={"plan_id": "3", "cpf_cnpj": "1"}).status_code == 400
    monkeypatch.setattr("app.services.asaas_subscriptions.create_subscription",
                        Mock(side_effect=AsaasSubscriptionError("Asaas indisponível")))
    failed = post(tenant, "/platform/subscription/checkout", data={"plan_id": "3", "cpf_cnpj": "52998224725"})
    assert failed.status_code == 502
    with env.app.app_context():
        assert OrganizationSubscription.query.filter_by(organization_id=1).count() == 0

    assert post(tenant_client(env.app, operator_id, "operacional"), "/platform/subscription/cancel").status_code == 403
    with env.app.app_context():
        db.session.add(OrganizationSubscription(organization_id=1, plan_id=3, status="active", provider="asaas"))
        db.session.commit()
    monkeypatch.setattr("app.services.asaas_subscriptions.cancel_subscription",
                        Mock(side_effect=AsaasSubscriptionError("Asaas indisponível")))
    assert post(tenant, "/platform/subscription/cancel").status_code == 502
    with env.app.app_context():
        assert OrganizationSubscription.query.filter_by(organization_id=1).one().status == "active"


def test_asaas_webhook_rejects_invalid_events(env, monkeypatch):
    monkeypatch.setattr("app.services.asaas_subscriptions.verify_webhook_token", lambda token: True)
    monkeypatch.setattr("app.routes.platform.process_asaas_event", Mock(side_effect=ValueError("evento inválido")))
    response = env.app.test_client().post("/platform/webhooks/asaas", json={"event": "X"},
                                          headers={"asaas-access-token": "t"})
    assert response.status_code == 400
    assert response.json == {"ok": False, "erro": "evento inválido"}
