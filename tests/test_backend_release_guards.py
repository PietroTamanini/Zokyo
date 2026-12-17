import io
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask
from PIL import Image
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import OrdemServico
from app.routes.transacoes import _month_range
from app.services.company_logo import MAX_LOGO_BYTES, save_company_logo
from app.services.finance import create_installments
from app.services.notifications import _recipient_is_current
from app.services.operational_alerts import _safe_webhook
from app.services.password_reset import _account_available, enviar_link
from app.services.scheduled_reports import scheduled_report_delivery_allowed
from app.services.tenant_site_bundle import SiteBundleError, _is_reserved_name, publish_bundle
from app.services.user_invites import find_valid_invite
from app.utils.auth import validar_senha_forte
from app.utils.email_delivery import send_email
from app.utils.public_links import public_token_url


def test_logo_rejects_excessive_bytes_and_image_dimensions():
    with pytest.raises(ValueError, match="10 MB"):
        save_company_logo(FileStorage(io.BytesIO(b"x" * (MAX_LOGO_BYTES + 1))), 1)
    with io.BytesIO() as stream:
        Image.new("RGB", (4097, 1)).save(stream, format="PNG")
        stream.seek(0)
        with pytest.raises(ValueError, match="4096 pixels"):
            save_company_logo(FileStorage(stream), 1)


def test_installments_reject_malformed_decimal():
    with pytest.raises(ValueError, match="Valor inválido"):
        create_installments(organization_id=1, valor="invalid")


@pytest.mark.parametrize("url", ["https://alerts.example:0/hook", "https://alerts.example:bad/hook"])
def test_alert_rejects_invalid_webhook_ports(url):
    assert not _safe_webhook(url)


@pytest.mark.parametrize("token", [None, "x" * 201])
def test_invite_rejects_missing_or_oversized_token_without_query(token):
    assert find_valid_invite(token) is None


def test_invalid_report_delivery_key_is_rejected_without_query():
    notification = SimpleNamespace(idempotency_key="invalid")
    assert not scheduled_report_delivery_allowed(notification)


@pytest.mark.parametrize("event,payload", [("coleta_unknown", {}), ("coleta_agendada", {})])
def test_collection_notification_skips_invalid_delivery_context(event, payload):
    item = SimpleNamespace(event_type=event, payload=payload, organization_id=1, os_id=None)
    assert not _recipient_is_current(item)


def test_notification_rejects_invalid_current_phone(monkeypatch):
    contact = SimpleNamespace(telefone="invalid")
    query_result = Mock()
    query_result.one_or_none.return_value = contact
    monkeypatch.setattr(db.session, "execute", lambda *_: query_result)
    item = SimpleNamespace(event_type="os_status_pronto", os_id=1, organization_id=1, channel="whatsapp", recipient="47999999999")
    assert not _recipient_is_current(item)


def test_token_link_rejects_unavailable_organization_and_invalid_origin(monkeypatch):
    app = Flask(__name__)
    app.add_url_rule("/verify/<token>", "verify", lambda token: token)
    app.config["PUBLIC_BASE_URL"] = "http://example.test"
    monkeypatch.setattr(db.session, "get", lambda *_: None)
    with app.test_request_context():
        with pytest.raises(ValueError, match="Empresa indisponível"):
            public_token_url("verify", "fixture", 1)
        with pytest.raises(ValueError, match="PUBLIC_BASE_URL HTTPS"):
            public_token_url("verify", "fixture", None)


def test_timezone_aware_delivery_keeps_warranty_active():
    order = OrdemServico(data_saida=datetime.now(timezone.utc) - timedelta(days=1), garantia_dias=90)
    assert order.em_garantia


def test_month_range_for_month_before_december():
    assert _month_range(11, 2026) == (datetime(2026, 11, 1), datetime(2026, 12, 1))


def test_password_validator_rejects_non_text():
    assert validar_senha_forte(["fixture"]) == ["A senha deve ser um texto."]


def test_email_rejects_invalid_display_name_before_smtp(monkeypatch):
    app = Flask(__name__)
    app.config.update(SMTP_HOST="smtp.example.test", MAIL_FROM="sender@example.test", MAIL_FROM_NAME="Name\nInvalid")

    def unexpected_connection(*args, **kwargs):
        pytest.fail("Invalid message reached SMTP")

    monkeypatch.setattr("app.utils.email_delivery.smtplib.SMTP", unexpected_connection)
    with app.app_context():
        result = send_email("recipient@example.test", "Subject", "Body")
    assert not result["sucesso"] and result["modo"] == "validacao"


def test_global_account_reset_delivery_warning(monkeypatch, caplog):
    app = Flask(__name__)
    app.add_url_rule("/reset/<token>", "auth.redefinir_senha", lambda token: token)
    app.config.update(SMTP_HOST="smtp.example.test", MAIL_FROM="sender@example.test")
    account = SimpleNamespace(ativo=True, organization_id=None, nome="Example", email="recipient@example.test")
    monkeypatch.setattr("app.utils.email_delivery.send_email", lambda *_: {"sucesso": False})
    with app.test_request_context():
        assert _account_available(account)
        enviar_link(account, "fixture")
    assert "entrega do e-mail de recuperação não foi confirmada" in caplog.text


def test_site_bundle_rejects_oversized_archive_before_unzipping(tmp_path, monkeypatch):
    app = Flask(__name__)
    app.config.update(SITES_UPLOAD_FOLDER=str(tmp_path), SITES_MAX_BUNDLE_MB=1)
    site = SimpleNamespace(organization_id=1)
    upload = FileStorage(io.BytesIO(b"x" * (2 * 1024 * 1024 + 1)), filename="site.zip")
    with app.app_context(), pytest.raises(SiteBundleError, match="excede o limite de upload"):
        publish_bundle(site, upload)
    monkeypatch.setattr("app.services.tenant_site_bundle.ntpath.isreserved", lambda name: name == "CON", raising=False)
    assert _is_reserved_name("CON")
