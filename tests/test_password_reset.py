import os
from urllib.parse import urlparse

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from app import create_app
from app.extensions import db
from app.models import EventoLog, Organization, PasswordResetToken, Usuario
from app.services.password_reset import consumir_token, criar_token, enviar_link, localizar_token


def make_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", WTF_CSRF_ENABLED=False)
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Teste", slug="teste"))
        db.session.commit()
    return app


def post_csrf(client, path, data):
    with client.session_transaction() as session:
        session["_csrf_token"] = "csrf-test-token"
    return client.post(path, data={**data, "_csrf_token": "csrf-test-token"})


def test_recuperacao_nao_enumera_email():
    app = make_app()
    with app.app_context():
        db.create_all()
    response = post_csrf(app.test_client(), "/recuperar-senha", {"email": "inexistente@example.com"})
    assert response.status_code == 302
    assert not app.extensions.get("password_reset_outbox")


def test_empresa_inativa_bloqueia_emissao_e_consumo_de_link():
    app = make_app()
    with app.app_context():
        user = Usuario(organization_id=1, nome="Admin", email="admin@example.test", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.flush()
        token, raw = criar_token(user, "127.0.0.1")
        db.session.commit()
        assert localizar_token(raw) is not None
        user.organization.ativo = False
        db.session.commit()
        assert localizar_token(raw) is None
        with pytest.raises(ValueError):
            criar_token(user, "127.0.0.1")
        with pytest.raises(ValueError):
            consumir_token(token, "Nova!Senha123")
        assert user.check_senha("Senha!123")


def test_recuperacao_respeita_empresa_do_dominio():
    app = make_app()
    app.config["TENANT_BASE_DOMAIN"] = "example.test"
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="outra", subdomain="outra"))
        user = Usuario(organization_id=1, nome="Admin", email="admin@example.test", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.flush()
        token, raw = criar_token(user, "127.0.0.1")
        db.session.commit()
        token_id = token.id
    client = app.test_client()
    path = f"/redefinir-senha/{raw}"
    wrong_domain = "https://outra.example.test"
    assert client.get(path, base_url=wrong_domain).status_code == 302
    with client.session_transaction(base_url=wrong_domain) as state:
        state["_csrf_token"] = "csrf-test-token"
    recovery = client.post("/recuperar-senha", base_url=wrong_domain, data={
        "_csrf_token": "csrf-test-token", "email": "admin@example.test",
    })
    assert recovery.status_code == 302
    assert recovery.location.endswith("/login")
    assert not app.extensions.get("password_reset_outbox")
    response = client.post(path, base_url=wrong_domain, data={
        "_csrf_token": "csrf-test-token", "senha": "Nova!Senha123", "confirmar_senha": "Nova!Senha123",
    })
    assert response.status_code == 302
    assert response.location.endswith("/recuperar-senha")
    valid_page = client.get(path, base_url="https://teste.example.test")
    assert valid_page.status_code == 200
    for reset_response in (response, valid_page):
        assert reset_response.cache_control.no_store and reset_response.cache_control.private
        assert reset_response.headers["Referrer-Policy"] == "no-referrer"
    with app.app_context():
        assert PasswordResetToken.query.count() == 1
        assert db.session.get(PasswordResetToken, token_id).usado_em is None


def test_recuperacao_limita_solicitacoes_da_conta_em_ips_diferentes():
    app = make_app()
    with app.app_context():
        db.create_all()
        user = Usuario(nome="Admin", email="admin@example.test", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as state:
        state["_csrf_token"] = "csrf-test-token"
    for index in range(1, 5):
        response = client.post("/recuperar-senha", data={
            "email": "admin@example.test", "_csrf_token": "csrf-test-token",
        }, environ_overrides={"REMOTE_ADDR": f"192.0.2.{index}"})
        assert response.status_code == 302
        assert response.location.endswith("/login")
    assert len(app.extensions["password_reset_outbox"]) == 3
    first_link = urlparse(app.extensions["password_reset_outbox"][0]["link"]).path
    with app.app_context():
        assert PasswordResetToken.query.count() == 3
        assert PasswordResetToken.query.filter_by(usado_em=None).count() == 3
    assert post_csrf(client, first_link, {"senha": "Nova!Senha123", "confirmar_senha": "Nova!Senha123"}).status_code == 302
    with app.app_context():
        assert PasswordResetToken.query.filter_by(usado_em=None).count() == 0


def test_falha_de_envio_nao_expoe_detalhes_da_recuperacao(monkeypatch, caplog):
    app = make_app()
    with app.app_context():
        db.create_all()
        user = Usuario(nome="Admin", email="admin@example.test", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()

    def fail(*_args):
        raise RuntimeError("token-ficticio-na-excecao")

    monkeypatch.setattr("app.routes.auth.enviar_link", fail)
    app.logger.addHandler(caplog.handler)
    try:
        response = post_csrf(app.test_client(), "/recuperar-senha", {"email": "admin@example.test"})
    finally:
        app.logger.removeHandler(caplog.handler)
    assert response.status_code == 302
    assert "RuntimeError" in caplog.text
    assert "token-ficticio-na-excecao" not in caplog.text


def test_reset_global_usa_origem_configurada_e_protege_token_do_cache():
    app = make_app()
    app.config["PUBLIC_BASE_URL"] = "https://zokyo.example.test"
    with app.app_context():
        db.create_all()
    user = Usuario(nome="Global", email="global@example.test", nivel="admin")
    with app.test_request_context("/", base_url="http://host-enviado.example.test"):
        enviar_link(user, "token-ficticio")
    link = app.extensions["password_reset_outbox"][0]["link"]
    assert link == "https://zokyo.example.test/redefinir-senha/token-ficticio"
    page = app.test_client().get("/redefinir-senha/token-ficticio")
    assert page.cache_control.no_store and page.cache_control.private
    assert page.headers["Referrer-Policy"] == "no-referrer"


def test_token_ja_consumido_nao_altera_senha_com_objeto_antigo():
    app = make_app()
    with app.app_context():
        db.create_all()
        user = Usuario(nome="Admin", email="stale@example.test", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
        token, _ = criar_token(user, "127.0.0.1")
        db.session.flush()
        consumir_token(token, "Primeira!Senha123")
        with pytest.raises(ValueError):
            consumir_token(token, "Segunda!Senha123")
        db.session.commit()
        assert user.check_senha("Primeira!Senha123")


def test_token_redefine_senha_uma_unica_vez(monkeypatch):
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario = Usuario(nome="Admin", email="admin@example.com", nivel="admin", ativo=True)
        usuario.set_senha("Senha!123")
        db.session.add(usuario)
        db.session.commit()

    client = app.test_client()
    response = post_csrf(client, "/recuperar-senha", {"email": "admin@example.com"})
    assert response.status_code == 302
    link = app.extensions["password_reset_outbox"][0]["link"]
    path = urlparse(link).path
    raw_token = path.rsplit("/", 1)[-1]

    with app.app_context():
        stored = PasswordResetToken.query.one()
        assert raw_token not in stored.token_hash
        assert stored.usado_em is None

    def no_longer_available(*args):
        raise ValueError("fixture token no longer available")

    with monkeypatch.context() as patch:
        patch.setattr("app.routes.auth.consumir_token", no_longer_available)
        rejected = post_csrf(client, path, {"senha": "Nova!Senha123", "confirmar_senha": "Nova!Senha123"})
        assert rejected.status_code == 302 and rejected.location.endswith("/recuperar-senha")

    response = post_csrf(client, path, {"senha": "Nova!Senha123", "confirmar_senha": "Nova!Senha123"})
    assert response.status_code == 302
    with app.app_context():
        usuario = Usuario.query.filter_by(email="admin@example.com").one()
        stored = PasswordResetToken.query.one()
        assert usuario.check_senha("Nova!Senha123")
        assert not usuario.check_senha("Senha!123")
        assert stored.usado_em is not None
        events = EventoLog.query.filter_by(modulo="usuarios", tipo="senha").order_by(EventoLog.id).all()
        assert [event.operacao for event in events] == [
            "Recuperacao de senha solicitada.",
            "Senha redefinida por token de recuperacao.",
        ]
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "admin@example.com" not in combined
        assert raw_token not in combined

    response = client.get(path)
    assert response.status_code == 302
