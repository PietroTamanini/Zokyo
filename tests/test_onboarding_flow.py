"""Authenticated setup must persist progress and isolate tenant drafts."""
import time

import pytest
from flask import url_for
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import Configuracao, Organization, Usuario


@pytest.fixture
def setup():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="setup-one"), Organization(id=2, nome="Two", slug="setup-two")])
        user = Usuario(organization_id=1, nome="Admin", email="setup@example.test", nivel="admin", ativo=True)
        user.set_senha("Test-password!123")
        db.session.add_all([user, Configuracao(organization_id=1), Configuracao(organization_id=2)])
        db.session.commit()
        user_id, version = user.id, user.security_version
    client = app.test_client()
    with client.session_transaction() as session:
        session.update(usuario_id=user_id, security_version=version, _last_active=time.time(), _csrf_token="setup-csrf")
    yield app, client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, path, data=None):
    return client.post(path, data=data or {}, headers={"X-CSRFToken": "setup-csrf"})


def test_entrypoint_is_unambiguous_and_renders_current_step(setup):
    app, client = setup
    with app.test_request_context():
        assert url_for("onboarding.index") == "/onboarding/"
    response = client.get("/onboarding/")
    assert response.status_code == 200
    assert b'name="nome_empresa"' in response.data
    assert b"step_{{" not in response.data


def test_steps_persist_encrypted_drafts_without_secrets_and_keep_previous_data(setup):
    app, client = setup
    first = post(client, "/onboarding/empresa_cadastro", {"owner_password": "Test-password!123", "nome_empresa": "Private business", "_csrf_token": "setup-csrf", "senha": "never-store"})
    assert first.status_code == 302
    assert first.location.endswith("/onboarding/dados_comerciais")
    second = post(client, "/onboarding/dados_comerciais", {"cidade": "Private city"})
    assert second.status_code == 302
    with app.app_context():
        db.session.expire_all()
        cfg = Configuracao.get(1)
        assert cfg.onboarding_step == 3
        assert cfg.onboarding_data == {"empresa_cadastro": {"nome_empresa": "Private business"}, "dados_comerciais": {"cidade": "Private city"}}
        assert not Configuracao.get(2).onboarding_data
        raw = db.session.execute(text("SELECT onboarding_data FROM configuracoes WHERE organization_id=1")).scalar_one()
        assert raw.startswith("zokyo-fernet:v1:")
        assert "Private" not in raw
    assert b"Private city" in client.get("/onboarding/dados_comerciais").data


@pytest.mark.parametrize("path", ["pular/unknown", "pular/primeira_os", "primeira_os"])
def test_invalid_or_future_submission_is_rejected_without_progress(setup, path):
    app, client = setup
    assert post(client, "/onboarding/" + path).status_code in {400, 404}
    with app.app_context():
        assert Configuracao.get(1).onboarding_step == 1
        assert not Configuracao.get(1).onboarding_completed


def test_skip_all_steps_and_completed_routes_redirect(setup):
    app, client = setup
    from app.routes.onboarding import ONBOARDING_STEPS
    for step in ONBOARDING_STEPS:
        assert post(client, "/onboarding/pular/" + step).status_code == 302
    with app.app_context():
        assert Configuracao.get(1).onboarding_completed
    assert client.get("/onboarding/").status_code == 302
    assert client.get("/onboarding/empresa_cadastro").status_code == 302
    assert post(client, "/onboarding/pular/empresa_cadastro").status_code == 302


def test_manual_completion_and_reset(setup):
    app, client = setup
    assert post(client, "/onboarding/concluir").status_code == 302
    assert post(client, "/onboarding/reset").status_code == 302
    with app.app_context():
        cfg = Configuracao.get(1)
        assert cfg.onboarding_step == 1
        assert cfg.onboarding_completed is False
        assert cfg.onboarding_data == {}


def test_invalid_password_renders_errors_without_advancing(setup):
    app, client = setup
    assert post(client, "/onboarding/empresa_cadastro", {"owner_password": "weak"}).status_code == 200  # pragma: allowlist secret — senha fictícia usada somente no teste
    with app.app_context():
        assert Configuracao.get(1).onboarding_step == 1


def test_future_get_redirects_to_current_step(setup):
    _, client = setup
    response = client.get("/onboarding/dados_comerciais")
    assert response.status_code == 302
    assert response.location.endswith("/onboarding/")


@pytest.mark.parametrize("number", range(1, 11))
def test_each_step_renders_and_valid_post_advances(setup, number):
    app, client = setup
    from app.routes.onboarding import ONBOARDING_STEPS, _is_onboarding_complete
    with app.app_context():
        cfg = Configuracao.get(1)
        cfg.onboarding_step = number
        db.session.commit()
        assert not _is_onboarding_complete(1)
    path = "/onboarding/" + ONBOARDING_STEPS[number - 1]
    assert client.get(path).status_code == 200
    assert post(client, path, {"owner_password": "Test-password!123"}).status_code == 302  # pragma: allowlist secret — senha fictícia usada somente no teste
    with app.app_context():
        assert Configuracao.get(1).onboarding_step == number + 1
        assert _is_onboarding_complete(1) is (number == 10)


def test_repeated_fields_and_previous_step_do_not_lose_progress(setup):
    from werkzeug.datastructures import MultiDict
    app, client = setup
    with app.app_context():
        Configuracao.get(1).onboarding_step = 3
        db.session.commit()
    assert post(client, "/onboarding/assistencia_config", MultiDict([("areas_atuacao", "phones"), ("areas_atuacao", "laptops"), ("api_token", "never-store")])).status_code == 302
    assert post(client, "/onboarding/dados_comerciais", {"cidade": "Test"}).status_code == 302
    with app.app_context():
        cfg = Configuracao.get(1)
        assert cfg.onboarding_step == 4
        assert cfg.onboarding_data["assistencia_config"] == {"areas_atuacao": ["phones", "laptops"]}
