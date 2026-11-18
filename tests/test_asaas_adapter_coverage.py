"""Contracts for billing failures, customer reuse, and subscription transitions."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from app.services import asaas_subscriptions as gateway


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("ASAAS_API_KEY", "test-api-token")
    monkeypatch.delenv("ASAAS_BASE_URL", raising=False)
    monkeypatch.setenv("ASAAS_SANDBOX", "true")


def test_settings_require_credentials_and_select_environment(monkeypatch):
    monkeypatch.delenv("ASAAS_API_KEY", raising=False)
    with pytest.raises(gateway.AsaasSubscriptionError, match="não configurada"):
        gateway._settings()
    monkeypatch.setenv("ASAAS_API_KEY", " test-token ")
    monkeypatch.setenv("ASAAS_SANDBOX", "false")
    monkeypatch.delenv("ASAAS_BASE_URL", raising=False)
    assert gateway._settings() == ("https://api.asaas.com/v3", "test-token")
    monkeypatch.setenv("ASAAS_BASE_URL", "https://billing.example.test/v3/")
    assert gateway._settings()[0] == "https://billing.example.test/v3"


@pytest.mark.parametrize("timeout", ["bad", "0", "-1", "NaN", "Infinity", "2.5"])
def test_request_timeout_and_transport_contract(configured, monkeypatch, timeout):
    monkeypatch.setenv("ASAAS_TIMEOUT", timeout)
    request = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: {"id": "ok"}))
    monkeypatch.setattr(gateway.requests, "request", request)
    assert gateway._request("GET", "/customers", params={"limit": 1}) == {"id": "ok"}
    kwargs = request.call_args.kwargs
    assert kwargs["timeout"] == (2.5 if timeout == "2.5" else 15)
    assert kwargs["allow_redirects"] is False
    assert kwargs["params"] == {"limit": 1}


def test_request_network_invalid_json_and_provider_errors(configured, monkeypatch):
    request = Mock(side_effect=requests.Timeout("offline"))
    monkeypatch.setattr(gateway.requests, "request", request)
    with pytest.raises(gateway.AsaasSubscriptionError, match="comunicar"):
        gateway._request("GET", "/customers")
    request.side_effect = None
    request.return_value = Mock(status_code=502)
    request.return_value.json.side_effect = ValueError("not json")
    with pytest.raises(gateway.AsaasSubscriptionError, match="HTTP 502"):
        gateway._request("GET", "/customers")
    request.return_value = SimpleNamespace(status_code=400, json=lambda: {"errors": [{"description": "invalid customer"}]})
    with pytest.raises(gateway.AsaasSubscriptionError, match="invalid customer"):
        gateway._request("POST", "/customers")


@pytest.mark.parametrize("found", [True, False])
def test_customer_lookup_or_creation(monkeypatch, found):
    subscription = SimpleNamespace(external_customer_id=None)
    organization = SimpleNamespace(id=42, nome="Test organization")
    admin = SimpleNamespace(email="admin@example.test")
    request = Mock(side_effect=[{"data": [{"id": "customer"}]}] if found else [{"data": []}, {"id": "customer"}])
    monkeypatch.setattr(gateway, "_request", request)
    assert gateway.ensure_customer(subscription, organization, admin, "123.456") == "customer"
    assert gateway.ensure_customer(subscription, organization, admin, "123.456") == "customer"
    assert request.call_count == (1 if found else 2)
    if not found:
        assert request.call_args.kwargs["json"]["cpfCnpj"] == "123456"


def test_customer_creation_requires_identifier(monkeypatch):
    monkeypatch.setattr(gateway, "_request", Mock(side_effect=[{}, {}]))
    with pytest.raises(gateway.AsaasSubscriptionError, match="identificador"):
        gateway.ensure_customer(SimpleNamespace(external_customer_id=None), SimpleNamespace(id=1, nome="Test"), SimpleNamespace(email="test@example.test"), "")


@pytest.mark.parametrize("trial,status,hosted", [(0, "pending", False), (7, "trialing", True), (100, "trialing", False)])
def test_subscription_creation_and_cancellation(monkeypatch, trial, status, hosted):
    subscription = SimpleNamespace(plan=SimpleNamespace(ciclo=None, nome="Test"), preco_mensal_cobrado=25, site_hospedado=hosted, external_customer_id="customer", cancelar_no_fim=True)
    request = Mock(return_value={"id": "subscription"})
    monkeypatch.setattr(gateway, "_request", request)
    gateway.create_subscription(subscription, SimpleNamespace(id=1), None, "", trial_days=trial)
    assert subscription.status == status
    assert subscription.external_id == "subscription"
    assert subscription.checkout_url is None
    assert request.call_args.kwargs["json"]["value"] == 25
    gateway.cancel_subscription(subscription)
    assert request.call_args.args == ("DELETE", "/subscriptions/subscription")
    assert subscription.status == "cancelled"
    assert subscription.cancelar_no_fim is False
    subscription.provider = "manual"
    request.reset_mock()
    gateway.cancel_subscription(subscription)
    request.assert_not_called()


@pytest.mark.parametrize("kwargs,message", [({"billing_type": "invalid"}, "pagamento"), ({"trial_days": None}, "teste"), ({"trial_days": "bad"}, "teste"), ({}, "preço")])
def test_subscription_rejects_invalid_input(kwargs, message):
    with pytest.raises(gateway.AsaasSubscriptionError, match=message):
        gateway.create_subscription(SimpleNamespace(plan=None, preco_mensal_cobrado=0), None, None, "", **kwargs)


def test_webhook_authentication(monkeypatch):
    monkeypatch.delenv("ASAAS_WEBHOOK_TOKEN", raising=False)
    assert not gateway.verify_webhook_token("anything")
    monkeypatch.setenv("ASAAS_WEBHOOK_TOKEN", "test-webhook-token")
    assert not gateway.verify_webhook_token("")
    assert not gateway.verify_webhook_token("incorrect")
    assert gateway.verify_webhook_token("test-webhook-token")


@pytest.mark.parametrize("payload", [[], "upstream failure", None])
@pytest.mark.parametrize("status", [200, 400])
def test_non_object_provider_response_is_controlled(configured, monkeypatch, payload, status):
    response = SimpleNamespace(status_code=status, json=lambda: payload)
    monkeypatch.setattr(gateway.requests, "request", Mock(return_value=response))
    with pytest.raises(gateway.AsaasSubscriptionError):
        gateway._request("POST", "/subscriptions")


@pytest.mark.parametrize("errors", [["invalid"], {"message": "invalid"}, [{"description": None}]])
def test_malformed_error_details_are_controlled(configured, monkeypatch, errors):
    response = SimpleNamespace(status_code=400, json=lambda: {"errors": errors})
    monkeypatch.setattr(gateway.requests, "request", Mock(return_value=response))
    with pytest.raises(gateway.AsaasSubscriptionError):
        gateway._request("POST", "/subscriptions")


def test_subscription_without_provider_id_does_not_change_local_status(monkeypatch):
    subscription = SimpleNamespace(plan=SimpleNamespace(ciclo="MONTHLY", nome="Test"), preco_mensal_cobrado=25, site_hospedado=False, external_customer_id="customer", status="inactive", provider="manual", external_id=None)
    monkeypatch.setattr(gateway, "_request", Mock(return_value={}))
    with pytest.raises(gateway.AsaasSubscriptionError, match="identificador"):
        gateway.create_subscription(subscription, SimpleNamespace(id=1), None, "")
    assert subscription.status == "inactive"
    assert subscription.provider == "manual"
    assert subscription.external_id is None


def test_subscription_redirect_is_rejected_without_following(configured, monkeypatch):
    request = Mock(return_value=SimpleNamespace(status_code=302, json=lambda: {"id": "unexpected"}))
    monkeypatch.setattr(gateway.requests, "request", request)
    with pytest.raises(gateway.AsaasSubscriptionError, match="HTTP 302"):
        gateway._request("POST", "/subscriptions")
    assert request.call_args.kwargs["allow_redirects"] is False
