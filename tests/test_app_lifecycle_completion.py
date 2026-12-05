"""Falhas de middleware, respostas de erro e comandos de auditoria isolados."""
import json
from unittest.mock import Mock

import pytest
from flask import g, session
from sqlalchemy import null
from test_completion_routes import env as env
from werkzeug.exceptions import BadGateway, GatewayTimeout, RequestTimeout

from app import create_app
from app.extensions import db
from app.models import Configuracao, Usuario


def before(app, name):
    return next(fn for fn in app.before_request_funcs[None] if fn.__name__ == name)


@pytest.mark.parametrize("code,error", [(408, RequestTimeout), (502, BadGateway), (504, GatewayTimeout)])
def test_special_error_handlers_support_html_and_json(env, code, error):
    app, _, _ = env
    for path in ("/api/synthetic", "/synthetic"):
        with app.test_request_context(path):
            handler = app.error_handler_spec[None][code][error]
            body, status = handler(error())
            assert status == code
            assert body.json["erro"] if path.startswith("/api/") else "<html" in body.lower()


def test_redis_session_configuration_does_not_connect(monkeypatch):
    import redis

    from config import DevelopmentConfig
    connection = redis.Redis(host="unused.invalid")
    monkeypatch.setattr(DevelopmentConfig, "REDIS_URL", "redis://unused.invalid/0")
    monkeypatch.setattr(redis.Redis, "from_url", Mock(return_value=connection))
    app = create_app("development")
    assert app.config["SESSION_REDIS"] is connection
    assert app.session_interface.key_prefix == "zokyo:session:"


def test_context_defaults_and_failed_config_read(env, monkeypatch):
    app, _, _ = env
    processor = next(fn for fn in app.template_context_processors[None] if fn.__name__ == "inject_globals")
    with app.test_request_context("/"):
        g.organization_id = 1
        assert processor()["cfg"].organization_id == 1
    monkeypatch.setattr(Configuracao, "get", Mock(side_effect=RuntimeError("unavailable")))
    with app.test_request_context("/"):
        g.organization_id = 1
        assert processor()["cfg"] is None


def test_host_resolver_failure_and_unmatched_routes(env, monkeypatch):
    app, client, _ = env
    monkeypatch.setattr("app.utils.tenancy.resolve_tenant_from_host", Mock(side_effect=RuntimeError("offline")))
    assert client.get("/healthz").status_code == 200
    assert client.get("/this-path-does-not-exist").status_code == 404


def test_non_platform_user_without_tenant_loses_session(env):
    app, client, _ = env
    with app.app_context():
        user = Usuario(organization_id=null(), nome="Sem tenant", email="orphan@example.test", nivel="consulta", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
        user_id = user.id
    with client.session_transaction() as state:
        state["usuario_id"] = user_id
    assert client.get("/app").status_code == 302
    with client.session_transaction() as state:
        assert "usuario_id" not in state


def test_billing_html_mutation_denied_before_change(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr("app.services.billing.assert_write_allowed", Mock(side_effect=PermissionError("Bloqueado")))
    with app.test_request_context("/os/adicionar", method="POST"):
        g.current_user = type("User", (), {"organization_id": 1})()
        with pytest.raises(Exception) as raised:
            before(app, "bloquear_escrita_sem_assinatura")()
        assert raised.value.code == 403


def test_static_rate_limit_and_cache_contract(env):
    app, client, _ = env
    app.config["RATE_LIMIT_ENABLED"] = True
    response = client.get("/static/css/errors.css")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, no-cache"
    conditional = client.get("/static/css/errors.css", headers={"If-None-Match": response.headers["ETag"]})
    assert conditional.status_code == 304
    assert conditional.headers["Cache-Control"] == "public, no-cache"
    assert client.get("/static/img/zokyo-logo.svg").headers["Cache-Control"] == "public, max-age=86400"


def test_authenticated_files_and_auth_forms_are_not_cacheable(env):
    app, client, order_id = env
    document = client.get(f"/os/imprimir/{order_id}")
    assert document.status_code == 200
    assert document.cache_control.private and document.cache_control.no_store
    assert not document.cache_control.public
    login = app.test_client().get("/login")
    assert login.cache_control.private and login.cache_control.no_store


def test_unmatched_route_guards_and_global_limit_short_circuit(env, monkeypatch):
    app, _, _ = env
    with app.test_request_context("/unknown-path", method="POST"):
        session.update(usuario_id=1, nivel="admin", security_version=1)
        assert before(app, "verificar_usuario_ativo")() is None
        assert before(app, "primeiro_acesso_redirect")() is None
    app.config["RATE_LIMIT_ENABLED"] = True
    hit = Mock(return_value=9)
    monkeypatch.setattr("app.utils.rate_limit.hit_rate_limit", hit)
    with app.test_request_context("/api/synthetic"):
        assert before(app, "aplicar_rate_limit_global")().status_code == 429
    hit.assert_called_once()


def test_audit_cli_clean_and_inconsistent_results(env, monkeypatch, tmp_path):
    app, _, _ = env
    runner = app.test_cli_runner()
    clean = runner.invoke(args=["audit-verify"])
    assert clean.exit_code == 0 and json.loads(clean.output)["errors"] == []
    checked = runner.invoke(args=["audit-verify", "--anchor-dir", str(tmp_path)])
    assert checked.exit_code == 0
    assert list(tmp_path.iterdir()) == []
    missing_directory = runner.invoke(args=["audit-verify", "--publish-anchor"])
    assert missing_directory.exit_code == 2
    published = runner.invoke(args=["audit-verify", "--anchor-dir", str(tmp_path), "--publish-anchor"])
    assert published.exit_code == 0, published.output
    anchor_file, = tmp_path.glob("*.audit-anchor.json")
    anchor = json.loads(anchor_file.read_text(encoding="utf-8"))
    assert anchor["head_hash"] == json.loads(clean.output)["head_hash"]
    assert json.loads(published.output) == json.loads(clean.output)
    missing_confirmation = runner.invoke(args=["audit-backfill"])
    assert missing_confirmation.exit_code != 0 and "--confirm" in missing_confirmation.output
    assert runner.invoke(args=["audit-backfill", "--confirm"]).exit_code == 0
    monkeypatch.setattr("app.services.audit_integrity.assert_event_chain", Mock(side_effect=ValueError("Âncora inválida")))
    assert runner.invoke(args=["audit-verify", "--anchor-dir", str(tmp_path)]).exit_code != 0
    monkeypatch.setattr("app.services.audit_integrity.verify_event_chain", lambda: {"errors": ["invalid"], "legacy": 0})
    assert runner.invoke(args=["audit-verify"]).exit_code != 0
