"""Credenciais válidas não atravessam áreas de acesso nem contornam 2FA."""

from sqlalchemy import null
from test_completion_routes import env as env

from app.extensions import db
from app.models import Usuario
from app.routes import auth


def test_logged_in_user_getting_platform_login_is_redirected(env):
    _, client, _ = env
    response = client.get("/platform/login")
    assert response.status_code == 302
    assert response.location.endswith("/app")


def test_valid_tenant_credentials_cannot_login_in_platform_area(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr(auth.time, "sleep", lambda _: None)
    client = app.test_client()
    with client.session_transaction() as state:
        state["_csrf_token"] = "area-csrf"
    response = client.post("/platform/login", data={"email": "admin.pages@example.com", "senha": "Senha!123", "_csrf_token": "area-csrf"})
    assert response.status_code == 200
    assert "pertence a uma empresa" in response.get_data(as_text=True)
    with client.session_transaction() as state:
        assert "usuario_id" not in state


def test_global_credentials_are_not_accepted_or_identified_in_tenant_login(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr(auth.time, "sleep", lambda _: None)
    with app.app_context():
        user = Usuario(organization_id=null(), nome="Global", email="global-area@example.test", nivel="admin",
            is_platform_admin=True, ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as state:
        state["_csrf_token"] = "area-csrf"
    response = client.post("/login", data={"email": "global-area@example.test", "senha": "Senha!123", "_csrf_token": "area-csrf"})
    assert response.status_code == 200
    assert "E-mail ou senha incorretos" in response.get_data(as_text=True)
    assert "administrador da plataforma" not in response.get_data(as_text=True)
    with client.session_transaction() as state:
        assert "usuario_id" not in state


def test_api_login_refuses_invalid_password_and_required_second_factor(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr(auth.time, "sleep", lambda _: None)
    client = app.test_client()
    assert client.post("/api/v1/login", json={"email": "admin.pages@example.com", "password": "wrong"}).status_code == 401  # pragma: allowlist secret
    app.config["REQUIRE_ADMIN_2FA"] = True
    assert client.post("/api/v1/login", json={"email": "admin.pages@example.com", "password": "Senha!123"}).status_code == 403  # pragma: allowlist secret


def test_regeneration_rejects_missing_token_at_route_layer(env):
    app, _, _ = env
    with app.test_request_context("/api/v1/reGenToken", method="POST"):
        body, code = auth.api_v1_regen_token()
        assert code == 401 and body.json["status"] is False


def test_api_login_rejects_non_string_credentials(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr(auth.time, "sleep", lambda _: None)
    client = app.test_client()
    for payload in ({"email": ["user@example.test"], "password": "value"},  # pragma: allowlist secret
                    {"email": "admin.pages@example.com", "password": ["value"]}):
        response = client.post("/api/v1/login", json=payload)
        assert response.status_code == 401
        assert response.json["status"] is False


def test_logout_without_current_user_and_twofactor_get(env):
    import time

    from app.services.two_factor import encrypt_secret
    app, _, _ = env
    with app.test_request_context("/logout", method="POST"):
        assert auth.logout().status_code == 302
    client = app.test_client()
    with client.session_transaction() as state:
        state["_csrf_token"] = "logout-csrf"
    assert client.post("/logout", data={"_csrf_token": "logout-csrf"}).status_code == 302
    with app.app_context():
        user = db.session.get(Usuario, 1)
        user.totp_enabled = True
        user.totp_secret_encrypted = encrypt_secret("JBSWY3DPEHPK3PXP")
        db.session.commit()
    with client.session_transaction() as state:
        state.update({"2fa_user_id": 1, "2fa_expires": time.time() + 300})
    assert client.get("/2fa").status_code == 200


def test_regeneration_handles_absent_prior_record_at_route_layer(env, monkeypatch):
    app, _, _ = env
    with app.test_request_context("/api/v1/reGenToken", method="POST"):
        user = db.session.get(Usuario, 1)
        monkeypatch.setattr("app.utils.auth.authenticate_bearer_session", lambda: user)
        monkeypatch.setattr("app.services.user_sessions.current_session_record", lambda *_args, **_kwargs: None)
        response, code = auth.api_v1_regen_token()
        assert code == 401 and response.json["status"] is False
