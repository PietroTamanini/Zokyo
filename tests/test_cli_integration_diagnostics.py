"""Diagnostics validate integration contracts without sending any real message."""
from unittest.mock import Mock

import pytest
from flask import Flask

from app.cli import register_cli


@pytest.fixture
def setup(monkeypatch):
    environment = {
        "WHATSAPP_CLOUD_API_TOKEN": "test-token",  # pragma: allowlist secret — credencial fictícia
        "WHATSAPP_CLOUD_PHONE_NUMBER_ID": "1234567890",
        "WHATSAPP_CLOUD_API_VERSION": "v23.0",
        "WHATSAPP_APP_SECRET": "test-secret",  # pragma: allowlist secret — credencial fictícia
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "test-verify",  # pragma: allowlist secret — credencial fictícia
        "WHATSAPP_CLOUD_TEMPLATES": '{"os_status_pronto":{"name":"ready_test","variables":["cliente"]}}',
    }
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    app = Flask(__name__)
    register_cli(app)
    return app.test_cli_runner()


@pytest.mark.parametrize("mapping", ["[]", "{", "{}", '{"os_status_pronto":null}', '{"os_status_pronto":{"name":"INVALID"}}'])
def test_invalid_mapping_fails_without_network(setup, monkeypatch, mapping):
    check = Mock()
    monkeypatch.setattr("app.utils.whatsapp.check_cloud_connection", check)
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", mapping)
    result = setup.invoke(args=["whatsapp-check", "--online"])
    assert result.exit_code != 0
    check.assert_not_called()
    assert "test-token" not in result.output
    assert "test-secret" not in result.output


@pytest.mark.parametrize("online,ok", [(False, True), (True, True), (True, False)])
def test_local_check_and_online_metadata_only(setup, monkeypatch, online, ok):
    check = Mock(return_value={"ok": ok, "erro": "metadata unavailable", "aviso": "metadata checked"})
    monkeypatch.setattr("app.utils.whatsapp.check_cloud_connection", check)
    result = setup.invoke(args=["whatsapp-check"] + (["--online"] if online else []))
    assert result.exit_code == (0 if ok else 1)
    assert check.call_count == (1 if online else 0)
    assert "test-token" not in result.output


def test_missing_configuration_reports_names_without_values(setup, monkeypatch):
    for name in ["WHATSAPP_CLOUD_API_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_WEBHOOK_VERIFY_TOKEN"]:
        monkeypatch.delenv(name)
    result = setup.invoke(args=["whatsapp-check"])
    assert result.exit_code != 0
    assert "WHATSAPP_APP_SECRET" in result.output
    assert "WHATSAPP_WEBHOOK_VERIFY_TOKEN" in result.output


def test_notification_command_honors_limit_and_bounds_without_real_delivery(setup, monkeypatch):
    process = Mock(return_value=7)
    monkeypatch.setattr("app.services.notifications.process_pending_notifications", process)
    result = setup.invoke(args=["notifications-process", "--limit", "10"])
    assert result.exit_code == 0
    assert "7" in result.output
    process.assert_called_once_with(limit=10)
    for limit in ["0", "501", "invalid"]:
        assert setup.invoke(args=["notifications-process", "--limit", limit]).exit_code != 0
    assert process.call_count == 1
