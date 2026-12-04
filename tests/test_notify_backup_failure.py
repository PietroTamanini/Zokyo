import builtins
import runpy
import sys
from email import message_from_string

import pytest

from scripts import notify_backup_failure


def test_cli_omits_smtp_error_details(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise notify_backup_failure.smtplib.SMTPAuthenticationError(535, b"private-server-detail")

    monkeypatch.setattr(notify_backup_failure, "send_backup_failure_alert", fail)
    monkeypatch.setattr(sys, "argv", ["notify_backup_failure.py", "--env-file", "private.env"])
    with pytest.raises(SystemExit) as exc:
        notify_backup_failure.main()
    assert exc.value.code == 1
    error = capsys.readouterr().err
    assert "SMTPAuthenticationError" in error
    assert "private-server-detail" not in error


class FakeSMTP:
    def __init__(self, host, port, timeout):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.started_tls = False
        self.logged_in = None
        self.message = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def ehlo(self):
        return None

    def starttls(self, context):
        assert context is not None
        self.started_tls = True

    def login(self, username, password):
        self.logged_in = (username, password)

    def send_message(self, message):
        self.message = message
        return {}


def test_failure_alert_uses_tls_and_omits_secrets(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=owner@example.test\n"
        "SMTP_HOST=smtp.example.test\n"
        "SMTP_PORT=587\n"
        "SMTP_USERNAME=mailer\n"
        "SMTP_PASSWORD=do-not-print\n"
        "SMTP_STARTTLS=true\n"
        "MAIL_FROM=zokyo@example.test\n",
        encoding="utf-8",
    )
    smtp = FakeSMTP("smtp.example.test", 587, 20)
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda host, port, timeout: smtp)
    monkeypatch.setattr(notify_backup_failure.socket, "gethostname", lambda: "sites-pi")

    notify_backup_failure.send_backup_failure_alert(env_file, "zokyo-backup-database.service")

    parsed = message_from_string(smtp.message.as_string())
    assert smtp.started_tls
    assert smtp.logged_in == ("mailer", "do-not-print")
    assert parsed["To"] == "owner@example.test"
    assert "zokyo-backup-database.service" in parsed.get_payload()
    assert "sites-pi" in parsed.get_payload()
    assert "do-not-print" not in parsed.as_string()


def test_failure_alert_rejects_unknown_unit_before_connecting(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("ALERT_EMAIL=x@example.test\n", encoding="utf-8")
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: pytest.fail("SMTP called"))

    with pytest.raises(ValueError, match="Unidade de backup inválida"):
        notify_backup_failure.send_backup_failure_alert(env_file, "arbitrary.service")


def test_failure_alert_without_auth_still_uses_starttls(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=owner@example.test\nSMTP_HOST=smtp.example.test\n"
        "SMTP_PORT=587\nMAIL_FROM=zokyo@example.test\nSMTP_STARTTLS=true\n",
        encoding="utf-8",
    )
    smtp = FakeSMTP("smtp.example.test", 587, 20)
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: smtp)

    notify_backup_failure.send_backup_failure_alert(env_file, "zokyo-backup-storage.service")

    assert smtp.started_tls
    assert smtp.logged_in is None
    assert smtp.message["Subject"] == "Zokyo: falha no backup automático"


def test_failure_alert_refuses_cleartext_smtp(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=owner@example.test\nSMTP_HOST=smtp.example.test\n"
        "MAIL_FROM=zokyo@example.test\nSMTP_STARTTLS=false\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: pytest.fail("SMTP called"))

    with pytest.raises(ValueError, match="exige SMTP_STARTTLS"):
        notify_backup_failure.send_backup_failure_alert(env_file, "zokyo-backup-storage.service")


def test_failure_alert_fails_when_smtp_rejects_some_recipients(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=ops@example.test,backup@example.test\n"
        "SMTP_HOST=smtp.example.test\nMAIL_FROM=zokyo@example.test\n",
        encoding="utf-8",
    )
    smtp = FakeSMTP("smtp.example.test", 587, 20)
    monkeypatch.setattr(smtp, "send_message", lambda message: {"backup@example.test": (550, b"Rejected")})
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: smtp)

    with pytest.raises(RuntimeError, match="recusou parte") as exc:
        notify_backup_failure.send_backup_failure_alert(env_file, "zokyo-backup-storage.service")

    assert "backup@example.test" not in str(exc.value)


@pytest.mark.parametrize(
    "contents, expected",
    [
        ("SMTP_HOST=smtp.example.test\nMAIL_FROM=x@example.test\n", "Canal de alerta SMTP"),
        ("ALERT_EMAIL=x@example.test\nSMTP_HOST=smtp.example.test\nMAIL_FROM=x@example.test\nSMTP_PORT=bad\n", "SMTP_PORT inválida"),
    ],
)
def test_failure_alert_rejects_incomplete_smtp_configuration(tmp_path, contents, expected):
    env_file = tmp_path / ".env"
    env_file.write_text(contents, encoding="utf-8")

    with pytest.raises(ValueError, match=expected):
        notify_backup_failure.send_backup_failure_alert(env_file, "zokyo-backup-database.service")


def test_failure_alert_cli_reads_unit_from_environment(monkeypatch, tmp_path, capsys):
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    calls = []
    monkeypatch.setattr(
        notify_backup_failure,
        "send_backup_failure_alert",
        lambda path, unit, *, test_mode=False: calls.append((path, unit, test_mode)),
    )
    monkeypatch.setenv("ZOKYO_BACKUP_UNIT", "zokyo-backup-storage.service")
    monkeypatch.setattr(
        "sys.argv",
        ["notify_backup_failure.py", "--env-file", str(env_file)],
    )

    assert notify_backup_failure.main() == 0
    assert calls == [(env_file, "zokyo-backup-storage.service", False)]
    assert "Alerta de falha" in capsys.readouterr().out


def test_failure_alert_test_mode_is_clearly_labeled(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=owner@example.test\nSMTP_HOST=smtp.example.test\n"
        "MAIL_FROM=zokyo@example.test\nSMTP_STARTTLS=true\n",
        encoding="utf-8",
    )
    smtp = FakeSMTP("smtp.example.test", 587, 20)
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: smtp)

    notify_backup_failure.send_backup_failure_alert(
        env_file, "zokyo-backup-freshness.service", test_mode=True,
    )

    payload = smtp.message.get_content()
    assert "teste do canal" in payload.lower()
    assert "nenhuma falha real" in payload.lower()
    assert smtp.message["Subject"] == "Zokyo: teste do alerta de backup"


def test_notifier_cli_entrypoint_sends_configured_unit(monkeypatch, tmp_path, capsys):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALERT_EMAIL=owner@example.test\nSMTP_HOST=smtp.example.test\n"
        "MAIL_FROM=zokyo@example.test\nSMTP_STARTTLS=true\n",
        encoding="utf-8",
    )
    smtp = FakeSMTP("smtp.example.test", 587, 20)
    monkeypatch.setattr(notify_backup_failure.smtplib, "SMTP", lambda *args, **kwargs: smtp)
    monkeypatch.setattr(sys, "argv", [
        "notify_backup_failure.py", "--env-file", str(env_file), "--unit", "zokyo-backup-freshness.service", "--test",
    ])

    with pytest.raises(SystemExit) as exc:
        runpy.run_path("scripts/notify_backup_failure.py", run_name="__main__")

    assert exc.value.code == 0
    assert smtp.message["To"] == "owner@example.test"
    assert "Teste do canal" in capsys.readouterr().out


def test_notifier_supports_execution_from_scripts_directory(monkeypatch):
    scripts_path = str(__import__("pathlib").Path("scripts").resolve())
    monkeypatch.syspath_prepend(scripts_path)
    real_import = builtins.__import__

    def import_without_package(name, *args, **kwargs):
        if name == "scripts.backup_database":
            raise ModuleNotFoundError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_package)
    runpy.run_path("scripts/notify_backup_failure.py", run_name="notifier_import_fallback")
