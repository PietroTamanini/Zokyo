import builtins
import logging
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from flask import Flask

from app import create_app
from app.extensions import db
from app.models import Notification, OperationalAlert, OperationalHeartbeat, Organization, Usuario
from app.utils import email_delivery, logging_config, observability, operational_metrics, rate_limit
from app.utils.rate_limit import (
    ApiRateLimit,
    LoginAttempt,
    check_lock,
    clear_fails,
    limpar_rate_limit_antigos,
    rate_limit_route,
    register_fail,
)


def test_email_delivery_testing_simulacao_smtp_e_fallback(monkeypatch, caplog):
    import ssl

    testing_app = Flask(__name__)
    testing_app.testing = True
    with testing_app.app_context():
        result = email_delivery.send_email("user@example.com", "Assunto", "Corpo")
        assert result == {"sucesso": True, "modo": "testing"}
        assert testing_app.extensions["email_outbox"][0]["to"] == "user@example.com"

    app = Flask(__name__)
    app.testing = False
    with app.app_context():
        assert email_delivery.send_email("user@example.com", "Assunto", "Corpo") == {
            "sucesso": False,
            "modo": "simulacao",
            "aviso": "SMTP não configurado",
        }

    class FakeSMTP:
        sent_subject = None
        logged_in = False
        started_tls = False

        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.example.com", 2525, 15)

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def starttls(self, *, context):
            assert context.check_hostname
            assert context.verify_mode == ssl.CERT_REQUIRED
            type(self).started_tls = True

        def login(self, username, password):
            type(self).logged_in = (username, password) == ("usuario", "senha")

        def send_message(self, message):
            type(self).sent_subject = message["Subject"]

    monkeypatch.setattr(email_delivery.smtplib, "SMTP", FakeSMTP)
    app.config.update(
        SMTP_HOST="smtp.example.com",
        SMTP_PORT=2525,
        SMTP_STARTTLS=True,
        SMTP_USERNAME="usuario",
        SMTP_PASSWORD="senha",
        MAIL_FROM="noreply@example.com",
    )
    with app.app_context():
        result = email_delivery.send_email("user@example.com", "S" * 250, "Corpo")
        assert result == {"sucesso": True, "modo": "smtp"}
        assert FakeSMTP.started_tls is True
        assert FakeSMTP.logged_in is True
        assert len(FakeSMTP.sent_subject) == 200

    class BrokenSMTP(FakeSMTP):
        def __enter__(self):
            raise OSError("detalhe-smtp-ficticio")

    monkeypatch.setattr(email_delivery.smtplib, "SMTP", BrokenSMTP)
    with app.app_context():
        assert email_delivery.send_email("user@example.com", "Assunto", "Corpo") == {
            "sucesso": False,
            "modo": "fallback",
                "erro": "Falha temporária de e-mail",
        }
    assert "Falha de entrega SMTP: OSError" in caplog.text
    assert "detalhe-smtp-ficticio" not in caplog.text
    app.config["SMTP_STARTTLS"] = False

    def reject_connection(*_args, **_kwargs):
        pytest.fail("Conexão SMTP inesperada")

    monkeypatch.setattr(email_delivery.smtplib, "SMTP", reject_connection)
    app.config["SMTP_STARTTLS"] = True
    with app.app_context():
        for recipient, subject, body in (
            ("user@example.com, outra@example.com", "Assunto", "Corpo"),
            ("user@example.com", "Duas\nlinhas", "Corpo"),
            ("user@example.com", "Assunto", None),
        ):
            assert email_delivery.send_email(recipient, subject, body)["retryable"] is False
        app.config["MAIL_FROM"] = "remetente-invalido"
        assert email_delivery.send_email("user@example.com", "Assunto", "Corpo")["erro"] == "Remetente SMTP inválido."
    app.config["MAIL_FROM"] = "noreply@example.com"
    app.config["SMTP_STARTTLS"] = False
    with app.app_context():
        result = email_delivery.send_email("user@example.com", "Assunto", "Corpo")
    assert result["sucesso"] is False
    assert result["retryable"] is False
    assert "STARTTLS" in result["erro"]


def test_observability_start_observe_e_sentry(monkeypatch):
    app = Flask(__name__)

    @app.route("/ok")
    def ok():
        observability.start_request_metrics()
        return observability.observe_response(app.response_class("ok", status=201))

    response = app.test_client().get("/ok")
    assert response.status_code == 201
    assert observability.init_sentry(app) is False

    sentry_module = types.ModuleType("sentry_sdk")
    captured = {}

    def fake_init(**kwargs):
        captured.update(kwargs)

    sentry_module.init = fake_init
    integrations_module = types.ModuleType("sentry_sdk.integrations")
    flask_module = types.ModuleType("sentry_sdk.integrations.flask")

    class FlaskIntegration:
        pass

    flask_module.FlaskIntegration = FlaskIntegration
    monkeypatch.setitem(sys.modules, "sentry_sdk", sentry_module)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations", integrations_module)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations.flask", flask_module)
    app.config.update(SENTRY_DSN="https://example.invalid/1", SENTRY_TRACES_SAMPLE_RATE=0.25, ENV="test")
    assert observability.init_sentry(app) is True
    assert captured["dsn"] == "https://example.invalid/1"
    assert captured["traces_sample_rate"] == 0.25
    assert captured["send_default_pii"] is False

    real_import = builtins.__import__

    def block_sentry_import(name, *args, **kwargs):
        if name.startswith("sentry_sdk"):
            raise ImportError("sem sentry")
        return real_import(name, *args, **kwargs)

    missing_app = Flask("missing-sentry")
    missing_app.config["SENTRY_DSN"] = "https://example.invalid/2"
    monkeypatch.setattr(builtins, "__import__", block_sentry_import)
    assert observability.init_sentry(missing_app) is False


def test_logging_mask_formatter_e_configuracao(tmp_path, monkeypatch):
    masked = logging_config._mask(
        "senha=abcdef token=123456 Bearer abcd1234 user@example.com "
        "123.456.789-00 12.345.678/0001-99 X-Forwarded-For: 10.20.30.40"
    )
    assert "senha=[REDACTED]" in masked
    assert "token=[REDACTED]" in masked
    assert "Bearer [REDACTED]" in masked
    assert "[EMAIL]" in masked
    assert "[CPF]" in masked
    assert "[CNPJ]" in masked
    assert "X-Forwarded-For: [IP]" in masked

    record = logging.LogRecord("test", logging.ERROR, __file__, 1, "msg %s", ("token=abcdef",), None)
    assert logging_config.MaskingFilter().filter(record) is True
    assert record.args == ("token=abcdef",)
    formatted = logging_config.JsonFormatter().format(record)
    assert '"level": "ERROR"' in formatted
    assert "token=[REDACTED]" in formatted
    mapping_record = logging.LogRecord(
        "test", logging.INFO, __file__, 1, "email=%(email)s count=%(count)d",
        {"email": "private@example.test", "count": 3}, None,
    )
    assert logging_config.MaskingFilter().filter(mapping_record) is True
    mapping_output = logging_config.JsonFormatter().format(mapping_record)
    assert "private@example.test" not in mapping_output
    assert "count=3" in mapping_output
    try:
        raise RuntimeError("falha")
    except RuntimeError:
        exc_record = logging.LogRecord("test", logging.ERROR, __file__, 1, "com excecao", (), sys.exc_info())
    assert "exception" in logging_config.JsonFormatter().format(exc_record)
    try:
        raise RuntimeError("falha para private@example.test em 192.0.2.10 token=abcdef")
    except RuntimeError:
        sensitive_error = logging.LogRecord("test", logging.ERROR, __file__, 1, "falha", (), sys.exc_info())
    json_error = logging_config.JsonFormatter().format(sensitive_error)
    text_error = logging_config.SafeTextFormatter("%(message)s").format(sensitive_error)
    for rendered in (json_error, text_error):
        assert "private@example.test" not in rendered
        assert "192.0.2.10" not in rendered
        assert "token=abcdef" not in rendered

    app = Flask(__name__)
    app.config["DEBUG"] = False
    monkeypatch.setenv("LOG_DIR", str(tmp_path))
    logging_config.configure_logging(app)
    assert app.logger.level == logging.INFO
    assert app.logger.propagate is False
    assert (tmp_path / "zokyo.log").exists()
    app.logger.warning("email=private@example.test")
    for handler in app.logger.handlers:
        handler.flush()
    file_log = (tmp_path / "zokyo.log").read_text(encoding="utf-8")
    assert "private@example.test" not in file_log
    assert "[EMAIL]" in file_log

    dev_app = Flask("dev")
    dev_app.config["DEBUG"] = True
    logging_config.configure_logging(dev_app)
    assert dev_app.logger.level == logging.DEBUG

    class BrokenRotatingFileHandler:
        def __init__(self, *_args, **_kwargs):
            raise OSError("sem permissao")

    monkeypatch.setattr(logging_config.logging.handlers, "RotatingFileHandler", BrokenRotatingFileHandler)
    broken_app = Flask("broken-log")
    broken_app.config["DEBUG"] = False
    logging_config.configure_logging(broken_app)
    assert broken_app.logger.level == logging.INFO


def _make_rate_limit_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()
        db.session.add(Organization(id=1, nome="Teste", slug="teste"))
        user = Usuario(organization_id=1, nome="Admin", email="admin@example.com", nivel="admin", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    @app.route("/limited")
    @rate_limit_route(max_hits=2, window_seconds=60)
    def limited():
        return {"ok": True}

    @app.route("/limited-abort")
    @rate_limit_route(max_hits=1, window_seconds=60, abort_code=403)
    def limited_abort():
        return {"ok": True}

    return app, user_id


def test_rate_limit_login_api_e_limpeza():
    app, user_id = _make_rate_limit_app()
    with app.app_context():
        assert check_lock("1.2.3.4") == (False, 0)
        assert register_fail("1.2.3.4", max_fails=2, lock_seconds=30) == 0
        assert register_fail("1.2.3.4", max_fails=2, lock_seconds=30) == 30
        blocked, remaining = check_lock("1.2.3.4")
        assert blocked is True
        assert remaining <= 30
        clear_fails("1.2.3.4")
        assert check_lock("1.2.3.4") == (False, 0)

        old = datetime.now(timezone.utc) - timedelta(minutes=10)
        login_key = rate_limit._login_rate_key("1.2.3.4")
        assert login_key.startswith("lr:") and len(login_key) <= 45
        attempt = db.session.get(LoginAttempt, login_key)
        attempt.falhas = 3
        attempt.ultima_falha = old
        attempt.bloqueado_ate = old
        db.session.commit()
        assert check_lock("1.2.3.4", window_minutes=5) == (False, 0)
        assert db.session.get(LoginAttempt, login_key).falhas == 0

    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = user_id
        session["nivel"] = "admin"
        session["perfil"] = "admin"
        session["_last_active"] = 9999999999
    assert client.get("/limited").status_code == 200
    assert client.get("/limited").status_code == 200
    too_many = client.get("/limited")
    assert too_many.status_code == 429
    assert "Retry-After" in too_many.headers
    assert client.get("/limited-abort").status_code == 200
    assert client.get("/limited-abort").status_code == 403

    with app.app_context():
        rec = ApiRateLimit.query.filter_by(endpoint="limited").one()
        assert rec.ip.startswith("ar:")
        assert rec.ip != "127.0.0.1"
        rec.janela_inicio = datetime.now(timezone.utc) - timedelta(seconds=120)
        db.session.commit()
    assert client.get("/limited").status_code == 200

    with app.app_context():
        old_cutoff = datetime.now(timezone.utc) - timedelta(days=8)
        db.session.add(LoginAttempt(ip="old", falhas=1, ultima_falha=old_cutoff))
        db.session.add(ApiRateLimit(ip="old", endpoint="old", hits=1, janela_inicio=old_cutoff))
        db.session.commit()
        limpar_rate_limit_antigos()
        assert db.session.get(LoginAttempt, "old") is None
        assert ApiRateLimit.query.filter_by(ip="old").count() == 0


def test_rate_limit_mysql_atomic_branch(monkeypatch):
    class Dialect:
        name = "mysql"

    class Bind:
        dialect = Dialect()

    record = types.SimpleNamespace(falhas=5, bloqueado_ate=None)
    executed = []
    commits = []
    monkeypatch.setattr(rate_limit.db.session, "get_bind", lambda: Bind())
    monkeypatch.setattr(rate_limit.db.session, "execute", lambda statement, params: executed.append((statement, params)))
    monkeypatch.setattr(rate_limit.db.session, "commit", lambda: commits.append(True))
    monkeypatch.setattr(rate_limit.db.session, "get", lambda _model, _ip: record)
    monkeypatch.setattr(rate_limit, "blind_index_key", lambda: b"unit-test-login-key".ljust(32, b"x"))

    assert rate_limit.register_fail("10.0.0.1", max_fails=5, lock_seconds=30) == 30
    assert record.falhas == 0
    record.falhas = 1
    assert rate_limit.register_fail("10.0.0.1", max_fails=5, lock_seconds=30) == 0
    assert executed
    assert executed[0][1]["ip"].startswith("lr:")
    assert commits


def test_hit_rate_limit_mysql_usa_upsert_atomico(monkeypatch, request):
    app, _user_id = _make_rate_limit_app()
    context = app.app_context()
    context.push()
    request.addfinalizer(context.pop)

    class Dialect:
        name = "mysql"

    class Bind:
        dialect = Dialect()

    record = types.SimpleNamespace(hits=2, janela_inicio=datetime.now(timezone.utc))
    query = types.SimpleNamespace(
        filter_by=lambda **_kwargs: types.SimpleNamespace(
            one=lambda: record,
            first=lambda: record,
        )
    )
    executed = []
    commits = []

    monkeypatch.setattr(rate_limit, "_dialect_name", lambda: Bind().dialect.name)
    monkeypatch.setattr(rate_limit.db.session, "execute", lambda statement, params: executed.append((statement, params)))
    monkeypatch.setattr(rate_limit.db.session, "commit", lambda: commits.append(True))
    monkeypatch.setattr(rate_limit.db.session, "expire_all", lambda: None)
    monkeypatch.setattr(ApiRateLimit, "query", query)

    assert rate_limit.hit_rate_limit("10.0.0.2", "global", max_hits=2, window_seconds=60) == 0
    record.hits = 3
    assert rate_limit.hit_rate_limit("10.0.0.2", "global", max_hits=2, window_seconds=60) > 0
    assert "ON DUPLICATE KEY UPDATE" in str(executed[0][0])
    assert executed[0][1]["ip"].startswith("ar:")
    assert len(commits) == 2


def test_hit_rate_limit_sqlite_usa_upsert_atomico_e_reinicia_janela(monkeypatch):
    from config import config as config_map

    monkeypatch.setattr(config_map["development"], "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:")
    app = create_app("development")
    app.config.update(TESTING=True, REDIS_URL="")
    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(rate_limit, "_now", lambda: now)
    with app.app_context():
        db.drop_all()
        db.create_all()
        assert rate_limit.hit_rate_limit("10.0.0.3", "global", 2, 60) == 0
        assert rate_limit.hit_rate_limit("10.0.0.3", "global", 2, 60) == 0
        assert rate_limit.hit_rate_limit("10.0.0.3", "global", 2, 60) > 0
        record = ApiRateLimit.query.one()
        assert record.hits == 3

        now += timedelta(seconds=61)
        assert rate_limit.hit_rate_limit("10.0.0.3", "global", 2, 60) == 0
        record = ApiRateLimit.query.one()
        assert record.hits == 1


def test_hit_rate_limit_backend_generico(monkeypatch):
    from config import config as config_map

    monkeypatch.setattr(config_map["development"], "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:")
    app = create_app("development")
    app.config.update(TESTING=True, REDIS_URL="")
    monkeypatch.setattr(rate_limit, "_dialect_name", lambda: "postgresql")
    now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(rate_limit, "_now", lambda: now)
    with app.app_context():
        db.drop_all()
        db.create_all()
        assert rate_limit.hit_rate_limit("10.0.0.5", "generic", 2, 60) == 0
        assert rate_limit.hit_rate_limit("10.0.0.5", "generic", 2, 60) == 0
        assert rate_limit.hit_rate_limit("10.0.0.5", "generic", 2, 60) > 0
        now += timedelta(seconds=61)
        assert rate_limit.hit_rate_limit("10.0.0.5", "generic", 2, 60) == 0
        assert ApiRateLimit.query.one().hits == 1


def test_hit_rate_limit_aceita_datetime_com_timezone(monkeypatch):
    app, _user_id = _make_rate_limit_app()
    aware_now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    record = types.SimpleNamespace(
        hits=3,
        janela_inicio=aware_now - timedelta(seconds=2),
    )
    query = types.SimpleNamespace(
        filter_by=lambda **_kwargs: types.SimpleNamespace(
            one=lambda: record,
            first=lambda: record,
        )
    )
    monkeypatch.setattr(rate_limit, "_now", lambda: aware_now)
    with app.app_context():
        monkeypatch.setattr(ApiRateLimit, "query", query)
        monkeypatch.setattr(rate_limit.db.session, "execute", lambda *_args, **_kwargs: None)
        monkeypatch.setattr(rate_limit.db.session, "commit", lambda: None)
        monkeypatch.setattr(rate_limit.db.session, "expire_all", lambda: None)
        for dialect in ("sqlite", "postgresql"):
            monkeypatch.setattr(rate_limit, "_dialect_name", lambda: dialect)
            assert rate_limit.hit_rate_limit("10.0.0.6", "aware", 2, 60) == 58


def test_operational_metrics_network_e_coleta(monkeypatch, tmp_path):
    class FakePath:
        def __init__(self, _value):
            pass

        def exists(self):
            return True

        def read_text(self, encoding):
            assert encoding == "utf-8"
            return "header\nheader\nsem-dois-pontos\neth0: 10 0 0 0 0 0 0 0 20 0 0 0 0 0 0 0\n"

    monkeypatch.setattr(operational_metrics, "Path", FakePath)
    assert operational_metrics._network_totals() == (10, 20)
    monkeypatch.setattr(operational_metrics, "Path", Path)
    assert operational_metrics._existing_path_for_disk_usage(tmp_path / "a" / "b") == tmp_path

    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()
        db.session.add(Organization(id=1, nome="Teste", slug="teste"))
        db.session.add(
            Notification(
                organization_id=1,
                channel="email",
                recipient="a@b.com",
                event_type="teste",
                idempotency_key="notif-1",
                payload={"body": "x"},
                status="pending",
            )
        )
        db.session.add(OperationalHeartbeat(job_name="job", last_success_at=datetime.now(timezone.utc)))
        db.session.add(OperationalAlert(source="job", severity="critical", message="erro", fingerprint="abc"))
        db.session.commit()
        pool = db.engine.pool
        monkeypatch.setattr(pool, "checkedout", lambda: 1, raising=False)
        monkeypatch.setattr(pool, "checkedin", lambda: 2, raising=False)
        monkeypatch.setattr(pool, "overflow", lambda: 3, raising=False)
        monkeypatch.setattr(operational_metrics.os, "getloadavg", lambda: (1.0, 2.0, 3.0), raising=False)
        monkeypatch.setattr(operational_metrics, "_network_totals", lambda: (1, 2))
        operational_metrics.collect_operational_metrics()
        execute = db.session.execute

        def with_aware_heartbeat(statement, *args, **kwargs):
            if list(statement.selected_columns.keys()) == ["job_name", "last_success_at"]:
                return types.SimpleNamespace(all=lambda: [("aware-job", datetime.now(timezone.utc))])
            return execute(statement, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(db.session, "execute", with_aware_heartbeat)
            operational_metrics.collect_operational_metrics()
            assert operational_metrics.HEARTBEAT_AGE.samples["aware-job"] >= 0
        monkeypatch.setattr(
            operational_metrics.os,
            "getloadavg",
            lambda: (_ for _ in ()).throw(OSError()),
            raising=False,
        )
        monkeypatch.setattr(operational_metrics, "_network_totals", lambda: (1, 2))
        operational_metrics.collect_operational_metrics()
