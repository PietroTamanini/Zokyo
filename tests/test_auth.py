import os
import time

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

import pyotp

import app as app_module
from app import create_app
from app.extensions import db
from app.models import Configuracao, EventoLog, Organization, UserSession, Usuario
from app.services.two_factor import consume_recovery_code, decrypt_secret, encrypt_secret, generate_recovery_codes


def make_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Teste", slug="test"))
        ativo = Usuario(nome="Ativo", email="ativo@example.com", nivel="admin", ativo=True)
        ativo.set_senha("Senha!123")
        inativo = Usuario(nome="Inativo", email="inativo@example.com", nivel="admin", ativo=False)
        inativo.set_senha("Senha!123")
        db.session.add_all([ativo, inativo])
        db.session.commit()
    return app


def csrf(client):
    with client.session_transaction() as session:
        session["_csrf_token"] = "csrf-token"
    return "csrf-token"


def test_primeiro_acesso_cria_admin_da_plataforma():
    app_module._tem_usuarios = False
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
    client = app.test_client()
    response = client.post("/primeiro-acesso", data={
        "_csrf_token": csrf(client),
        "nome": "Admin Plataforma",
        "email": "platform@example.com",
        "senha": "Senha!123",
        "confirmar_senha": "Senha!123",
    })
    assert response.status_code == 302
    assert response.location.endswith("/platform/login")
    with app.app_context():
        admin = Usuario.query.filter_by(email="platform@example.com").one()
        assert admin.is_platform_admin is True
        assert admin.organization_id is None
        assert Organization.query.count() == 0
    response = client.post("/platform/login", data={
        "_csrf_token": csrf(client),
        "email": "platform@example.com",
        "senha": "Senha!123",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/platform")
    home = client.get("/")
    assert home.status_code == 302
    assert home.headers["Location"].endswith("/platform")
    assert client.get("/platform").status_code == 200
    with app.app_context():
        assert Configuracao.query.count() == 0
        session_record = UserSession.query.one()
        assert session_record.organization_id is None
        login_event = EventoLog.query.filter_by(tipo="login").one()
        assert login_event.organization_id is None


def test_login_respeita_empresa_do_dominio():
    app = make_app()
    app.config["TENANT_BASE_DOMAIN"] = "example.test"
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="outra", subdomain="outra"))
        db.session.commit()
    client = app.test_client()
    form = {"email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": "csrf-token"}
    wrong_host = "https://outra.example.test"
    right_host = "https://test.example.test"
    for host in (wrong_host, right_host):
        with client.session_transaction(base_url=host) as state:
            state["_csrf_token"] = "csrf-token"
    assert client.post("/login", base_url=wrong_host, data=form).status_code == 200
    with client.session_transaction(base_url=wrong_host) as state:
        assert "usuario_id" not in state
    assert client.post("/login", base_url=right_host, data=form).status_code == 302
    assert client.get("/app", base_url=right_host).status_code == 200
    with client.session_transaction(base_url=right_host) as state:
        authenticated = dict(state)
    with client.session_transaction(base_url=wrong_host) as state:
        state.update(authenticated)
    assert client.get("/app", base_url=wrong_host).status_code == 403

    credentials = {"email": "ativo@example.com", "password": "Senha!123"}  # pragma: allowlist secret
    assert app.test_client().post("/api/v1/login", base_url=wrong_host, json=credentials).status_code == 401
    login = app.test_client().post("/api/v1/login", base_url=right_host, json=credentials)
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json['token']}"}
    assert app.test_client().get("/api/v1", base_url=wrong_host, headers=headers).status_code == 401
    assert app.test_client().get("/api/v1", base_url=right_host, headers=headers).status_code == 200
    app.config["REQUIRE_ADMIN_2FA"] = True
    assert app.test_client().get("/api/v1", base_url=right_host, headers=headers).status_code == 401
    app.config["REQUIRE_ADMIN_2FA"] = False
    with app.app_context():
        user = Usuario.query.filter_by(email="ativo@example.com").one()
        user.must_change_password = True
        db.session.commit()
    assert app.test_client().get("/api/v1", base_url=right_host, headers=headers).status_code == 401
    with app.app_context():
        user = Usuario.query.filter_by(email="ativo@example.com").one()
        user.must_change_password = False
        user.security_version += 1
        db.session.commit()
    assert app.test_client().get("/api/v1", base_url=right_host, headers=headers).status_code == 401


def test_login_logout_e_csrf():
    app = make_app()
    client = app.test_client()
    assert client.post("/login", data={"email": "ativo@example.com", "senha": "Senha!123"}).status_code == 400
    response = client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["nivel"] == "admin"
        assert session["session_token"]
        session["_last_active"] = time.time()
    with app.app_context():
        assert UserSession.query.filter_by(revoked_at=None).count() == 1
    response = client.post("/logout", data={"_csrf_token": csrf(client)})
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert "usuario_id" not in session
    with app.app_context():
        assert UserSession.query.filter(UserSession.revoked_at.is_not(None)).count() == 1


def test_senha_temporaria_exige_troca_antes_de_usar_o_sistema():
    app = make_app()
    client = app.test_client()
    logged_out = client.get("/primeiro-login/senha")
    assert logged_out.status_code == 302
    assert logged_out.headers["Location"].endswith("/login")
    with app.app_context():
        user = Usuario.query.filter_by(email="ativo@example.com").one()
        user.must_change_password = True
        db.session.commit()

    response = client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/primeiro-login/senha")
    assert client.get("/api/v1/conta").status_code == 403
    blocked_page = client.get("/dashboard")
    assert blocked_page.status_code == 302
    assert blocked_page.headers["Location"].endswith("/primeiro-login/senha")
    page = client.get("/primeiro-login/senha")
    assert page.status_code == 200
    assert "Crie sua senha pessoal".encode() in page.data

    mismatch = client.post("/primeiro-login/senha", data={
        "_csrf_token": csrf(client), "senha": "Nova!Senha456", "confirmar_senha": "Outra!Senha789",
    })
    assert mismatch.status_code == 200
    same_as_temporary = client.post("/primeiro-login/senha", data={
        "_csrf_token": csrf(client), "senha": "Senha!123", "confirmar_senha": "Senha!123",
    })
    assert same_as_temporary.status_code == 200

    weak = client.post("/primeiro-login/senha", data={
        "_csrf_token": csrf(client), "senha": "fraca", "confirmar_senha": "fraca",
    })
    assert weak.status_code == 200
    with app.app_context():
        assert Usuario.query.filter_by(email="ativo@example.com").one().must_change_password is True

    changed = client.post("/primeiro-login/senha", data={
        "_csrf_token": csrf(client), "senha": "Nova!Senha456", "confirmar_senha": "Nova!Senha456",
    })
    assert changed.status_code == 302
    assert changed.headers["Location"].endswith("/login")
    with app.app_context():
        user = Usuario.query.filter_by(email="ativo@example.com").one()
        assert user.must_change_password is False
        assert user.check_senha("Nova!Senha456")
        assert UserSession.query.filter_by(revoked_at=None).count() == 0


def test_primeiro_login_redireciona_conta_inexistente_ou_sem_troca_pendente():
    from flask import session

    from app.routes.auth import primeiro_login_senha

    app = make_app()
    with app.app_context():
        with app.test_request_context("/primeiro-login/senha"):
            response = primeiro_login_senha()
            assert response.headers["Location"].endswith("/login")

        with app.test_request_context("/primeiro-login/senha"):
            session["usuario_id"] = 99999
            response = primeiro_login_senha()
            assert response.headers["Location"].endswith("/app")

        with app.test_request_context("/primeiro-login/senha"):
            session["usuario_id"] = Usuario.query.filter_by(email="ativo@example.com").one().id
            session["auth_area"] = "platform"
            response = primeiro_login_senha()
            assert response.headers["Location"].endswith("/platform")


def test_troca_de_senha_temporaria_precede_configuracao_2fa_admin():
    """Evita ciclo entre a troca obrigatória de senha e o setup do 2FA."""
    app = make_app()
    app.config["REQUIRE_ADMIN_2FA"] = True
    with app.app_context():
        user = Usuario.query.filter_by(email="ativo@example.com").one()
        user.must_change_password = True
        db.session.commit()

    client = app.test_client()
    login = client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert login.status_code == 302
    assert login.headers["Location"].endswith("/primeiro-login/senha")
    page = client.get("/primeiro-login/senha")
    assert page.status_code == 200
    assert "Crie sua senha pessoal".encode() in page.data


def test_usuario_lista_e_revoga_sessao_secundaria():
    app = make_app()
    first = app.test_client()
    second = app.test_client()
    for client in (first, second):
        client.post("/login", data={
            "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
        })
    page = first.get("/seguranca/sessoes")
    assert page.status_code == 200
    assert "Sessões e dispositivos".encode("utf-8") in page.data
    assert b"127.0.0.1" in page.data
    with app.app_context():
        from sqlalchemy import text

        from app.utils.field_crypto import PREFIX

        raw_ip = db.session.execute(text(
            "SELECT ip_address FROM user_sessions ORDER BY id LIMIT 1"
        )).scalar_one()
        assert raw_ip.startswith(PREFIX)
        second_record_id = UserSession.query.order_by(UserSession.id.desc()).first().id
    assert first.post(
        f"/seguranca/sessoes/{second_record_id}/revogar",
        data={"_csrf_token": csrf(first)},
    ).status_code == 302
    response = first.post("/seguranca/sessoes/revogar-outras", data={"_csrf_token": csrf(first)})
    assert response.status_code == 302
    assert second.get("/").status_code == 302


def test_admin_revoga_todas_as_proprias_sessoes():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    with app.app_context():
        user_id = Usuario.query.filter_by(email="ativo@example.com").one().id
    response = client.post(
        f"/api/usuarios/{user_id}/revogar-sessoes",
        headers={"X-CSRFToken": csrf(client)},
    )
    assert response.status_code == 200
    with client.session_transaction() as current:
        assert "usuario_id" not in current


def test_usuario_inativo_nao_autentica():
    app = make_app()
    client = app.test_client()
    response = client.post("/login", data={
        "email": "inativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert response.status_code == 200
    with client.session_transaction() as session:
        assert "usuario_id" not in session


def test_novo_usuario_recebe_onboarding_e_pode_concluir():
    app = make_app()
    with app.app_context():
        usuario = Usuario.query.filter_by(email="ativo@example.com").one()
        usuario.onboarding_completed = False
        db.session.commit()
    client = app.test_client()
    response = client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert "/ajuda?onboarding=1" in response.headers["Location"]
    assert client.get(response.headers["Location"]).status_code == 200
    response = client.post("/ajuda/concluir", data={"_csrf_token": csrf(client)})
    assert response.status_code == 302
    with app.app_context():
        assert Usuario.query.filter_by(email="ativo@example.com").one().onboarding_completed is True


def test_admin_com_2fa_so_autentica_apos_totp():
    app = make_app()
    secret = pyotp.random_base32()
    with app.app_context():
        usuario = Usuario.query.filter_by(email="ativo@example.com").one()
        usuario.totp_secret_encrypted = encrypt_secret(secret)
        usuario.totp_enabled = True
        db.session.commit()
        user_id = usuario.id

    client = app.test_client()
    response = client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/2fa")
    with client.session_transaction() as session:
        assert "usuario_id" not in session
        assert session["2fa_user_id"] == user_id

    response = client.post("/2fa", data={
        "codigo": pyotp.TOTP(secret).now(), "_csrf_token": csrf(client),
    })
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["usuario_id"] == user_id
        assert "2fa_user_id" not in session


def test_codigo_de_recuperacao_e_consumido_uma_vez():
    app = make_app()
    with app.app_context():
        usuario = Usuario.query.filter_by(email="ativo@example.com").one()
        codes, hashes = generate_recovery_codes(1)
        usuario.recovery_codes_hash = hashes
        assert consume_recovery_code(usuario, codes[0]) is True
        assert consume_recovery_code(usuario, codes[0]) is False


def test_admin_ativa_2fa_com_confirmacao_totp():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={
        "email": "ativo@example.com", "senha": "Senha!123", "_csrf_token": csrf(client),
    })
    response = client.get("/seguranca/2fa")
    assert response.status_code == 200
    assert b"QR Code" in response.data
    with app.app_context():
        usuario = Usuario.query.filter_by(email="ativo@example.com").one()
        secret = decrypt_secret(usuario.totp_secret_encrypted)
        assert usuario.totp_enabled is False
    response = client.post("/seguranca/2fa", data={
        "codigo": pyotp.TOTP(secret).now(), "_csrf_token": csrf(client),
    })
    assert response.status_code == 200
    assert "Códigos de recuperação".encode("utf-8") in response.data
    with app.app_context():
        usuario = Usuario.query.filter_by(email="ativo@example.com").one()
        assert usuario.totp_enabled is True
        assert len(usuario.recovery_codes_hash) == 8
