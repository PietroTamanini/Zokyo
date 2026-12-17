import time
import types
from datetime import datetime, timedelta, timezone

import pyotp
from werkzeug.datastructures import MultiDict
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import Configuracao, Notification, Organization, PasswordResetToken, UserSession, Usuario
from app.services.two_factor import TRUSTED_BROWSER_COOKIE, decrypt_secret, encrypt_secret, generate_recovery_codes
from app.utils import whatsapp


def _app_with_users():
    app = create_app("development")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SECRET_KEY="auth-config-edge-key",
        WTF_CSRF_ENABLED=False,
        SERVER_NAME="example.test",
    )
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Auth", slug="auth"))
        admin = Usuario(nome="Admin", email="admin@auth.test", nivel="admin", ativo=True, organization_id=1)
        admin.set_senha("Senha!123")
        user = Usuario(nome="Operador", email="op@auth.test", nivel="operacional", ativo=True, organization_id=1)
        user.set_senha("Senha!123")
        cfg = Configuracao(nome_empresa="Auth Config")
        db.session.add_all([admin, user, cfg])
        db.session.commit()
        return app, admin.id, user.id


def _empty_app():
    app = create_app("development")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SECRET_KEY="first-access-edge-key",
        WTF_CSRF_ENABLED=False,
        SERVER_NAME="example.test",
    )
    with app.app_context():
        db.create_all()
    return app


def _csrf(client):
    with client.session_transaction() as session:
        session["_csrf_token"] = "edge-csrf"
    return "edge-csrf"


def _login(client, email="admin@auth.test", senha="Senha!123"):
    return client.post("/login", data={"email": email, "senha": senha, "_csrf_token": _csrf(client)})


def _admin_session(client, admin_id):
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["perfil"] = "admin"
        session["usuario_nome"] = "Admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "edge-csrf"


def _form(client, path, data=None):
    with client.session_transaction() as session:
        session["_csrf_token"] = "edge-csrf"
    payload = MultiDict(data or {})
    payload.add("_csrf_token", "edge-csrf")
    return client.post(path, data=payload, headers={"X-CSRFToken": "edge-csrf"})


def _json(client, path, payload=None):
    with client.session_transaction() as session:
        session["_csrf_token"] = "edge-csrf"
    return client.post(path, json=payload or {}, headers={"X-CSRFToken": "edge-csrf"})


def test_2fa_lembra_navegador_por_um_dia_e_sessao_expira_em_15_minutos(monkeypatch):
    app, admin_id, _ = _app_with_users()
    started = now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)
    secret = pyotp.random_base32()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.totp_enabled = True
        admin.totp_secret_encrypted = encrypt_secret(secret)
        db.session.commit()

    browser = app.test_client()
    assert _login(browser).location.endswith("/2fa")
    verified = _form(browser, "/2fa", {"codigo": pyotp.TOTP(secret).now()})
    token = browser.get_cookie(TRUSTED_BROWSER_COOKIE, domain="example.test").value
    cookie = next(header for header in verified.headers.getlist("Set-Cookie") if header.startswith(TRUSTED_BROWSER_COOKIE))
    assert "Max-Age=86400" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie

    now = started + 3599
    browser.get("/api/whatsapp/status")
    with browser.session_transaction() as state:
        assert state["_last_active"] == started
    now = started + 3600
    assert browser.get("/login").location.endswith("/login")
    with browser.session_transaction() as state:
        assert "usuario_id" not in state
    assert _login(browser, senha="incorreta").status_code == 200
    assert not _login(browser).location.endswith("/2fa")
    with browser.session_transaction() as state:
        assert state["usuario_id"] == admin_id
    assert browser.get_cookie(TRUSTED_BROWSER_COOKIE, domain="example.test").value == token
    assert _login(app.test_client()).location.endswith("/2fa")

    now = started + 24 * 60 * 60 + 1
    assert _login(browser).location.endswith("/2fa")
    assert _form(browser, "/2fa", {"codigo": pyotp.TOTP(secret).now()}).status_code == 302
    assert _form(browser, "/logout").status_code == 302
    assert browser.get_cookie(TRUSTED_BROWSER_COOKIE, domain="example.test") is None
    assert _login(browser).location.endswith("/2fa")


def test_2fa_lembrete_perde_validade_ao_mudar_versao_de_seguranca():
    app, admin_id, _ = _app_with_users()
    secret = pyotp.random_base32()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.totp_enabled = True
        admin.totp_secret_encrypted = encrypt_secret(secret)
        db.session.commit()
    browser = app.test_client()
    assert _login(browser).location.endswith("/2fa")
    assert _form(browser, "/2fa", {"codigo": pyotp.TOTP(secret).now()}).status_code == 302
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.security_version += 1
        db.session.commit()
    assert _login(browser).location.endswith("/2fa")


def test_auth_fluxos_de_erro_2fa_sessoes_reset_e_primeiro_acesso(monkeypatch):
    app, admin_id, _user_id = _app_with_users()
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    client = app.test_client()

    assert client.get("/login").status_code == 200
    _admin_session(client, admin_id)
    assert client.get("/login").status_code == 302
    assert client.post("/logout", data={"_csrf_token": _csrf(client)}).status_code == 302
    assert client.post("/logout", data={"_csrf_token": _csrf(client)}).status_code == 302

    import app.routes.auth as auth_routes

    monkeypatch.setattr("app.utils.rate_limit.check_lock", lambda ip: (True, 10))
    assert client.post("/login", data={"email": "admin@auth.test", "senha": "Senha!123", "_csrf_token": _csrf(client)}).status_code == 429
    monkeypatch.setattr("app.utils.rate_limit.check_lock", lambda ip: (False, 0))
    monkeypatch.setattr("app.utils.rate_limit.register_fail", lambda ip: 30)
    assert client.post("/login", data={"email": "bad", "senha": "x", "_csrf_token": _csrf(client)}).status_code == 200
    assert client.post("/login", data={"email": "admin@auth.test", "senha": "errada", "_csrf_token": _csrf(client)}).status_code == 200

    assert client.get("/2fa").status_code == 302
    with client.session_transaction() as session:
        session["2fa_user_id"] = admin_id
        session["2fa_expires"] = time.time() - 1
    assert client.get("/2fa").status_code == 302
    with client.session_transaction() as session:
        session["2fa_user_id"] = admin_id
        session["2fa_expires"] = time.time() + 300
    assert client.get("/2fa").status_code == 302
    secret = pyotp.random_base32()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.totp_secret_encrypted = encrypt_secret(secret)
        admin.totp_enabled = True
        codes, hashes = generate_recovery_codes(1)
        admin.recovery_codes_hash = hashes
        db.session.commit()
    with client.session_transaction() as session:
        session["2fa_user_id"] = admin_id
        session["2fa_expires"] = time.time() + 300
        session["_csrf_token"] = "edge-csrf"
    assert _form(client, "/2fa", {"codigo": "000000"}).status_code == 200
    with client.session_transaction() as session:
        session["2fa_user_id"] = admin_id
        session["2fa_expires"] = time.time() + 300
        session["_csrf_token"] = "edge-csrf"
    assert _form(client, "/2fa", {"codigo": codes[0]}).status_code == 302

    assert client.get("/seguranca/2fa").status_code == 200
    assert _form(client, "/seguranca/2fa", {"codigo": "000000"}).status_code == 302
    assert _form(client, "/seguranca/2fa/desativar", {"senha": "errada", "codigo": "000000"}).status_code == 302
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        secret = decrypt_secret(admin.totp_secret_encrypted)
    assert _form(client, "/seguranca/2fa/desativar", {"senha": "Senha!123", "codigo": pyotp.TOTP(secret).now()}).status_code == 302

    _login(client)
    with app.app_context():
        record_id = UserSession.query.filter_by(user_id=admin_id, revoked_at=None).order_by(UserSession.id.desc()).first().id
    assert _form(client, f"/seguranca/sessoes/{record_id}/revogar").status_code == 302
    _login(client)
    assert _form(client, "/seguranca/sessoes/revogar-outras").status_code == 302

    assert client.get("/recuperar-senha").status_code == 200
    monkeypatch.setattr(auth_routes, "enviar_link", lambda *_: (_ for _ in ()).throw(RuntimeError("smtp")))
    assert _form(client, "/recuperar-senha", {"email": "admin@auth.test"}).status_code == 302
    with app.app_context():
        token = PasswordResetToken.query.order_by(PasswordResetToken.id.desc()).first()
        raw = "raw-reset"
        token.token_hash = auth_routes.localizar_token.__globals__["_hash"](raw)
        token.expira_em = datetime.now(timezone.utc) + timedelta(minutes=30)
        token.usado_em = None
        db.session.commit()
    assert client.get(f"/redefinir-senha/{raw}").status_code == 200
    assert _form(client, f"/redefinir-senha/{raw}", {"senha": "Nova!1234", "confirmar_senha": "Outra!1234"}).status_code == 200
    assert _form(client, f"/redefinir-senha/{raw}", {"senha": "fraca", "confirmar_senha": "fraca"}).status_code == 200

    first = _empty_app().test_client()
    assert first.get("/primeiro-acesso").status_code == 200
    assert first.get("/register").status_code == 302
    for payload in (
        {},
        {"nome": "Admin", "email": "admin@first.test", "senha": "Senha!123", "confirmar_senha": "Outra!123"},
        {"nome": "Admin", "email": "admin@first.test", "senha": "fraca", "confirmar_senha": "fraca"},
        {"nome": "Admin", "email": "bad", "senha": "Senha!123", "confirmar_senha": "Senha!123"},
        {"nome": "A", "email": "admin@first.test", "senha": "Senha!123", "confirmar_senha": "Senha!123"},
    ):
        assert first.post("/primeiro-acesso", data={**payload, "_csrf_token": _csrf(first)}).status_code == 200
    assert first.post("/primeiro-acesso", data={
        "nome": "Admin First",
        "email": "admin@first.test",
        "senha": "Senha!123",
        "confirmar_senha": "Senha!123",
        "empresa_nome": "Primeira Empresa",
        "_csrf_token": _csrf(first),
    }).status_code == 302
    assert first.get("/primeiro-acesso").status_code == 302
    assert first.post("/primeiro-acesso", data={
        "nome": "Admin First Novo",
        "email": "admin2@first.test",
        "senha": "Senha!123",
        "confirmar_senha": "Senha!123",
        "_csrf_token": _csrf(first),
    }).status_code == 302

    no_lock_app = _empty_app()
    no_lock_app._primeiro_acesso_lock = None
    no_lock = no_lock_app.test_client()
    assert no_lock.post("/primeiro-acesso", data={
        "nome": "Admin Sem Lock",
        "email": "admin@nolock.test",
        "senha": "Senha!123",
        "confirmar_senha": "Senha!123",
        "_csrf_token": _csrf(no_lock),
    }).status_code == 302


def test_configuracoes_rotas_e_whatsapp_utils(monkeypatch):
    app, admin_id, _user_id = _app_with_users()
    client = platform_client(app, "edge-csrf")
    original_enviar_whatsapp = whatsapp.enviar_whatsapp
    original_status_wpp = whatsapp.status_wpp

    with app.app_context():
        notification = Notification(
            organization_id=1,
            channel="whatsapp",
            recipient="47999999999",
            event_type="test",
            idempotency_key="edge",
            payload={},
            status="failed",
        )
        db.session.add(notification)
        db.session.commit()
        notification_id = notification.id

    assert client.get("/platform/companies/1/settings/notifications?status=failed&page=-1").status_code == 200
    monkeypatch.setattr("app.services.notifications.retry_notification", lambda notification_id, organization_id: (_ for _ in ()).throw(LookupError()))
    assert _form(client, f"/platform/companies/1/settings/notifications/{notification_id}/retry").status_code == 404
    monkeypatch.setattr("app.services.notifications.retry_notification", lambda notification_id, organization_id: (_ for _ in ()).throw(ValueError("estado invalido")))
    assert _form(client, f"/platform/companies/1/settings/notifications/{notification_id}/retry").status_code == 302
    monkeypatch.setattr("app.services.notifications.retry_notification", lambda notification_id, organization_id: None)
    assert _form(client, f"/platform/companies/1/settings/notifications/{notification_id}/retry").status_code == 302

    for payload in (
        {"nome_empresa": ""},
        {"nome_empresa": "Empresa", "cnpj": "111"},
        {"nome_empresa": "Empresa", "email": "bad"},
        {"nome_empresa": "Empresa", "telefone": "123"},
        {"nome_empresa": "Empresa", "primary_color": "blue"},
    ):
        assert _form(client, "/platform/companies/1/settings/save", payload).status_code == 302
    assert _form(client, "/platform/companies/1/settings/save", {
        "nome_empresa": "Empresa Edge",
        "cnpj": "04.252.011/0001-10",
        "email": "empresa@example.test",
        "telefone": "47999999999",
        "primary_color": "#111111",
        "accent_color": "#222222",
        "dias_vencimento": "x",
    }).status_code == 302
    with app.app_context():
        cfg = Configuracao.get()
        assert cfg.nome_empresa != "Empresa Edge"
    assert _form(client, "/platform/companies/1/settings/os-options", MultiDict([
        ("status_key[]", "recepcao"),
        ("status_label[]", "Recepção"),
        ("status_key[]", "aguardando_peca"),
        ("status_label[]", "Aguardando peça"),
        ("status_key[]", "entregue"),
        ("status_label[]", "Entregue"),
        ("priority_key[]", "normal"),
        ("priority_label[]", "Normal"),
        ("priority_key[]", "alta"),
        ("priority_label[]", "Alta"),
        ("attendance_key[]", "balcao"),
        ("attendance_label[]", "Balcão"),
        ("attendance_key[]", "coleta"),
        ("attendance_label[]", "Coleta"),
        ("entry_checklist_key[]", "liga"),
        ("entry_checklist_label[]", "Liga"),
        ("entry_checklist_key[]", "tela"),
        ("entry_checklist_label[]", "Tela"),
    ])).status_code == 302
    with app.app_context():
        cfg = Configuracao.get()
        assert cfg.get_os_status_map()["aguardando_peca"] == "Aguardando peça"
        assert cfg.get_os_priority_map()["alta"] == "Alta"
        assert cfg.get_attendance_type_map()["coleta"] == "Coleta"
        assert cfg.get_entry_checklist_options()[1]["label"] == "Tela"
    assert _form(client, "/platform/companies/1/settings/dashboard", {
        "meta_receita_mensal": "x",
        "alerta_caixa_minimo": "x",
        "alerta_estoque_minimo": "x",
        "alerta_vencimento_dias": "x",
    }).status_code == 302
    with app.app_context():
        cfg = Configuracao.get()
        assert cfg.meta_receita_mensal != "x"
    assert _form(client, "/platform/companies/1/settings/dashboard", {
        "meta_receita_mensal": "100",
        "alerta_caixa_minimo": "50",
        "alerta_estoque_minimo": "2",
        "alerta_vencimento_dias": "3",
    }).status_code == 302

    monkeypatch.setattr("app.utils.whatsapp.status_wpp", lambda: {"status": "ok"})
    assert client.get("/api/whatsapp/status").get_json() == {"status": "ok"}
    assert _json(client, "/api/whatsapp/teste", {}).status_code == 400
    monkeypatch.setattr("app.utils.whatsapp.enviar_whatsapp", lambda numero, mensagem: {"numero": numero, "ok": True})
    assert _json(client, "/api/whatsapp/teste", {"numero": "47999999999"}).get_json()["ok"] is True
    assert _json(client, "/api/message-templates", {"event_type": "", "channel": "sms", "body": ""}).status_code == 400

    monkeypatch.setattr(whatsapp, "enviar_whatsapp", original_enviar_whatsapp)
    monkeypatch.setattr(whatsapp, "status_wpp", original_status_wpp)

    monkeypatch.delenv("WHATSAPP_CLOUD_API_TOKEN", raising=False)
    assert whatsapp._cloud_config() is None
    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "token")
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "abc")
    monkeypatch.setenv("WHATSAPP_CLOUD_API_VERSION", "v20.0")
    assert whatsapp._cloud_config() is None
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "12345")
    assert whatsapp._cloud_config() == ("token", "12345", "v20.0")

    class FakeResponse:
        def __init__(self, status_code=200, payload=None):
            self.status_code = status_code
            self._payload = payload or {"messages": [{"id": "msg-1"}], "status": "online"}

        def json(self):
            return self._payload

    monkeypatch.setattr(whatsapp.requests, "post", lambda *args, **kwargs: FakeResponse())
    assert whatsapp.enviar_whatsapp("47999999999", "Oi")["modo"] == "whatsapp_cloud"
    monkeypatch.setattr(whatsapp.requests, "post", lambda *args, **kwargs: FakeResponse(500, {"erro": "fail"}))
    assert whatsapp.enviar_whatsapp("47999999999", "Oi")["sucesso"] is False
    monkeypatch.setattr(whatsapp.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(whatsapp.RequestException("offline")))
    assert whatsapp.enviar_whatsapp("47999999999", "Oi")["modo"] == "fallback"

    monkeypatch.delenv("WHATSAPP_CLOUD_API_TOKEN", raising=False)
    assert whatsapp.enviar_whatsapp("47999999999", "Oi")["modo"] == "simulacao"
    assert whatsapp.status_wpp()["modo"] == "simulacao"

    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "token")
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "12345")
    monkeypatch.setenv("WHATSAPP_CLOUD_API_VERSION", "v20.0")
    assert whatsapp.status_wpp() == {"status": "configurado", "modo": "whatsapp_cloud"}

    monkeypatch.setattr(Configuracao, "get", lambda: (_ for _ in ()).throw(RuntimeError("sem cfg")))
    fake_os = types.SimpleNamespace(
        id=7,
        valor_total=12.5,
        marca="Marca",
        modelo="Modelo",
        solucao="Pronto",
        cliente=types.SimpleNamespace(nome="Cliente"),
    )
    assert "Zokyo Platform" in whatsapp.mensagem_os_pronta(fake_os)
