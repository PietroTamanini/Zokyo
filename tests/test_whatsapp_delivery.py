import hashlib
import hmac
import json

import pytest

from app import create_app
from app.extensions import db
from app.models import EventoLog, Notification, Organization
from app.services.notifications import enqueue_whatsapp, process_notification
from app.utils import whatsapp


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "test-meta-token")
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "123456")
    monkeypatch.setenv("WHATSAPP_CLOUD_API_VERSION", "v23.0")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "test-app-secret")
    monkeypatch.setenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "test-verify-token")
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", json.dumps({
        "os_status_pronto": {"name": "os_pronta", "language": "pt_BR", "variables": ["cliente", "os_id"]},
    }))
    monkeypatch.setenv("REDIS_URL", "")
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="Um", slug="um"),
                            Organization(id=2, nome="Dois", slug="dois")])
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def callback(client, state, *, phone_id="123456", message_id="wamid.test", signed=True):
    raw = json.dumps({"object": "whatsapp_business_account", "entry": [{"changes": [{
        "field": "messages", "value": {"metadata": {"phone_number_id": phone_id},
        "statuses": [{"id": message_id, "status": state, "timestamp": "1794090000",
                      "errors": [{"code": 131026, "message": "DO NOT STORE PERSONAL DATA"}]}]},
    }]}]}).encode()
    signature = "sha256=" + hmac.new(b"test-app-secret", raw, hashlib.sha256).hexdigest()
    return client.post("/api/whatsapp/webhook", data=raw, content_type="application/json",
                       headers={"X-Hub-Signature-256": signature if signed else "invalid"})


def signed_payload(client, payload):
    raw = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(b"test-app-secret", raw, hashlib.sha256).hexdigest()
    return client.post("/api/whatsapp/webhook", data=raw, content_type="application/json",
                       headers={"X-Hub-Signature-256": signature})


@pytest.mark.parametrize("payload", [None, [], {}, {"object": "other"},
    {"object": "whatsapp_business_account", "entry": {}}])
def test_signed_invalid_event_is_rejected_without_audit(configured, payload):
    assert signed_payload(configured.test_client(), payload).status_code == 400
    with configured.app_context():
        assert Notification.query.count() == 0
        assert EventoLog.query.filter_by(tipo="whatsapp_delivery").count() == 0


def test_webhook_requires_configuration_and_limits_body(configured, monkeypatch):
    client = configured.test_client()
    monkeypatch.delenv("WHATSAPP_APP_SECRET")
    assert client.post("/api/whatsapp/webhook", json={}).status_code == 503
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "test-app-secret")
    assert client.post("/api/whatsapp/webhook", data=b"x" * (1024 * 1024 + 1)).status_code == 413
    monkeypatch.delenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN")
    assert client.get("/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=").status_code == 403


@pytest.mark.parametrize("value", [None, [], {"metadata": None},
    {"metadata": {"phone_number_id": "123456"}, "statuses": {}},
    {"metadata": {"phone_number_id": "123456"}, "statuses": [None, {},
        {"id": "wamid.test", "status": "unknown", "timestamp": "1794090000"},
        {"id": "wamid.test", "status": "read"},
        {"id": "wamid.test", "status": "read", "timestamp": "invalid"},
        {"id": "wamid.test", "status": "read", "timestamp": 10 ** 100}]}])
def test_malformed_nested_events_preserve_delivery_state(configured, value):
    with configured.app_context():
        db.session.add(Notification(organization_id=1, channel="whatsapp", recipient="47999999999",
            event_type="test", idempotency_key="malformed", payload={}, status="sent",
            provider_message_id="wamid.test", provider_phone_number_id="123456", delivery_status="accepted"))
        db.session.commit()
    response = signed_payload(configured.test_client(), {
        "object": "whatsapp_business_account", "entry": [None, {"changes": {}},
            {"changes": [None, {"value": value}]}]})
    assert response.status_code == 200
    with configured.app_context():
        item = Notification.query.one()
        assert item.delivery_status == "accepted"
        assert item.delivery_updated_at is None
        assert item.status == "sent"
        assert EventoLog.query.filter_by(tipo="whatsapp_delivery").count() == 0


def test_template_send_acceptance_then_signed_delivery(configured, monkeypatch):
    captured = {}

    class Reply:
        status_code = 200
        def json(self):
            return {"messages": [{"id": "wamid.test"}]}

    def post(url, **kwargs):
        captured.update(kwargs)
        return Reply()
    monkeypatch.setattr(whatsapp.requests, "post", post)
    with configured.app_context():
        item, _ = enqueue_whatsapp(1, "55999999999", "Prévia", "os_status_pronto", "one",
                                  template_context={"cliente": "Ana", "os_id": "0012"})
        item_id = item.id
        item = process_notification(item_id)
        assert item.delivery_status == "accepted"
        assert item.provider_phone_number_id == "123456"
        assert captured["json"]["to"] == "5555999999999"  # DDD 55 sem DDI.
        assert captured["json"]["type"] == "template"
        assert captured["json"]["template"]["components"][0]["parameters"] == [
            {"type": "text", "text": "Ana"}, {"type": "text", "text": "0012"},
        ]
        other = Notification(organization_id=2, channel="whatsapp", recipient="47999999999",
                             event_type="test", idempotency_key="other", payload={},
                             provider_message_id="wamid.test", provider_phone_number_id="999",
                             delivery_status="accepted")
        db.session.add(other)
        db.session.commit()
    client = configured.test_client()
    assert callback(client, "delivered", signed=False).status_code == 401
    assert callback(client, "delivered", phone_id="888").status_code == 200
    with configured.app_context():
        assert db.session.get(Notification, item_id).delivery_status == "accepted"
    assert callback(client, "delivered").status_code == 200
    assert callback(client, "delivered").status_code == 200
    assert callback(client, "sent").status_code == 200
    assert callback(client, "read").status_code == 200
    assert callback(client, "failed").status_code == 200
    with configured.app_context():
        item = db.session.get(Notification, item_id)
        assert item.delivery_status == "read"
        assert item.delivery_error_code is None
        assert Notification.query.filter_by(organization_id=2).one().delivery_status == "accepted"
        assert EventoLog.query.filter_by(tipo="whatsapp_delivery").count() == 2


def test_callback_verification_and_failure_do_not_retry_accepted_send(configured):
    client = configured.test_client()
    assert client.get("/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=wrong").status_code == 403
    response = client.get("/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=test-verify-token&hub.challenge=123")
    assert response.status_code == 200 and response.data == b"123"
    with configured.app_context():
        db.session.add(Notification(organization_id=1, channel="whatsapp", recipient="47999999999",
            event_type="test", idempotency_key="fail", payload={}, status="sent",
            provider_message_id="wamid.test", provider_phone_number_id="123456", delivery_status="accepted"))
        db.session.commit()
    assert callback(client, "failed").status_code == 200
    with configured.app_context():
        item = Notification.query.one()
        assert item.status == "sent"  # A aceitação não agenda novo envio após callback de falha.
        assert item.delivery_status == "failed"
        assert item.delivery_error_code == 131026
        assert "PERSONAL DATA" not in str(item.payload)


@pytest.mark.parametrize("status_code,retryable", [(400, False), (401, False), (429, True), (503, True)])
def test_http_errors_are_classified_without_storing_meta_payload(configured, monkeypatch, status_code, retryable):
    class Reply:
        def __init__(self):
            self.status_code = status_code
        def json(self):
            return {"error": {"code": 131047, "message": "DO NOT LEAK"}}
    monkeypatch.setattr(whatsapp.requests, "post", lambda *args, **kwargs: Reply())
    result = whatsapp.enviar_whatsapp("47999999999", "Oi")
    assert not result["sucesso"]
    assert result["retryable"] is retryable
    assert result["error_code"] == 131047
    assert "DO NOT LEAK" not in str(result)


def test_missing_wamid_and_bad_template_fail_closed(configured, monkeypatch):
    class Reply:
        status_code = 200
        def json(self):
            return {"messages": []}
    monkeypatch.setattr(whatsapp.requests, "post", lambda *args, **kwargs: Reply())
    assert whatsapp.enviar_whatsapp("47999999999", "Oi")["sucesso"] is False
    assert whatsapp.enviar_whatsapp("123", "Oi")["retryable"] is False
    with configured.app_context():
        item, _ = enqueue_whatsapp(1, "47999999999", "Oi", "os_status_pronto", "bad")
        assert process_notification(item.id).status == "failed"
        assert item.attempts == 1
    result = configured.test_cli_runner().invoke(args=["whatsapp-check"])
    assert result.exit_code == 0
    assert "test-meta-token" not in result.output
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", "invalid")
    assert configured.test_cli_runner().invoke(args=["whatsapp-check"]).exit_code != 0


def test_in_flight_notification_cannot_be_claimed_twice(configured, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app.services.notifications import process_pending_notifications, retry_notification
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", "{}")
    calls = []
    with configured.app_context():
        item, _ = enqueue_whatsapp(1, "47999999999", "Oi", "test", "claim")
        item_id = item.id
        def send(*args, **kwargs):
            calls.append(True)
            assert process_notification(item_id).status == "processing"
            with pytest.raises(ValueError):
                retry_notification(item_id, 1)
            return {"sucesso": True, "modo": "whatsapp_cloud"}
        monkeypatch.setattr("app.services.notifications.enviar_whatsapp", send)
        assert process_notification(item_id).status == "sent"
        assert process_notification(item_id).status == "sent"
        assert len(calls) == 1
        abandoned, _ = enqueue_whatsapp(1, "47999999999", "Oi", "test", "abandoned")
        abandoned.status = "processing"
        abandoned.updated_at = datetime.now(timezone.utc) - timedelta(minutes=20)
        db.session.commit()
        assert process_pending_notifications() == 0
        assert db.session.get(Notification, abandoned.id).status == "manual_required"


def test_timeout_is_not_retried_automatically(configured, monkeypatch):
    monkeypatch.setenv("WHATSAPP_CLOUD_TEMPLATES", "{}")
    def timeout(*args, **kwargs):
        raise whatsapp.RequestException("DO NOT LEAK")
    monkeypatch.setattr(whatsapp.requests, "post", timeout)
    with configured.app_context():
        item, _ = enqueue_whatsapp(1, "47999999999", "Oi", "test", "timeout")
        assert process_notification(item.id).status == "manual_required"
        assert "DO NOT LEAK" not in str(item.payload)


def test_connection_routes_allow_platform_and_block_tenant(configured, monkeypatch):
    from sqlalchemy import null

    from app.models import Usuario
    with configured.app_context():
        admin = Usuario(organization_id=null(), nome="Global", email="global@example.test",
                        nivel="admin", ativo=True, is_platform_admin=True)
        tenant = Usuario(organization_id=1, nome="Tenant", email="tenant@example.test",
                         nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        tenant.set_senha("Senha!123")
        db.session.add_all([admin, tenant])
        db.session.commit()
        admin_id, tenant_id = admin.id, tenant.id
        first = Notification(organization_id=1, channel="whatsapp", recipient="47999999999",
                             event_type="only_company_one", idempotency_key="queue-one", payload={}, status="failed")
        other = Notification(organization_id=2, channel="whatsapp", recipient="47999999999",
                             event_type="only_company_two", idempotency_key="queue-two", payload={}, status="failed")
        db.session.add_all([first, other])
        db.session.commit()
        other_id = other.id
    monkeypatch.setattr(whatsapp, "check_cloud_connection", lambda: {"ok": True})
    client = configured.test_client()
    for user_id, expected in ((admin_id, 200), (tenant_id, 403)):
        with client.session_transaction() as state:
            state.update(usuario_id=user_id, nivel="admin", _last_active=9999999999,
                         _csrf_token="test-csrf", security_version=1)
        assert client.get("/api/whatsapp/status").status_code == expected
        assert client.post("/api/whatsapp/conexao", headers={"X-CSRFToken": "test-csrf"}).status_code == expected
        listing = client.get("/platform/companies/1/settings/notifications")
        if user_id == admin_id:
            assert listing.status_code == 200
            assert b"only_company_one" in listing.data
            assert b"only_company_two" not in listing.data
            assert client.post(f"/platform/companies/1/settings/notifications/{other_id}/retry",
                               headers={"X-CSRFToken": "test-csrf"}).status_code == 404
        else:
            assert listing.status_code == 403
