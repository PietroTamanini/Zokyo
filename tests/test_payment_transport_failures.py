"""Billing failures stay controlled and never follow redirects with credentials."""
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from flask import Flask

from app.services import payment_gateways as gateway


@pytest.fixture
def context():
    app = Flask(__name__)
    app.config.update(ASAAS_API_KEY="test-api-key", ASAAS_SANDBOX=True)  # pragma: allowlist secret — valor fictício de teste
    with app.app_context():
        yield app


@pytest.mark.parametrize("timeout", [None, "bad", 0, -1, "NaN", "Infinity", "2.5"])
def test_timeout_is_positive_and_finite(context, timeout):
    context.config["ASAAS_TIMEOUT"] = timeout
    assert gateway._asaas_timeout() == (2.5 if timeout == "2.5" else 15)


def test_transport_preserves_credentials_without_following_redirects(context, monkeypatch):
    request = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: {"id": "payment"}))
    monkeypatch.setattr(gateway.requests, "request", request)
    assert gateway._asaas_request("POST", "/payments", json={"value": 10}) == {"id": "payment"}
    assert request.call_args.kwargs["allow_redirects"] is False
    assert request.call_args.kwargs["headers"]["access_token"] == "test-api-key"


@pytest.mark.parametrize("status,payload", [(200, []), (200, None), (200, "invalid"), (302, {}), (400, []), (400, "invalid"), (400, {"errors": ["invalid"]}), (400, {"errors": {"error": "invalid"}}), (400, {"errors": [{"description": None}]}), (400, {"errors": [{"description": 123}]}), (500, {"message": "offline"})])
def test_invalid_provider_shapes_and_redirects_are_domain_errors(context, monkeypatch, status, payload):
    response = SimpleNamespace(status_code=status, json=lambda: payload)
    monkeypatch.setattr(gateway.requests, "request", Mock(return_value=response))
    with pytest.raises(gateway.PaymentGatewayError):
        gateway._asaas_request("POST", "/payments")


@pytest.mark.parametrize("status", [200, 500])
def test_invalid_json_is_controlled(context, monkeypatch, status):
    response = Mock(status_code=status, text="not json")
    response.json.side_effect = ValueError("invalid JSON")
    monkeypatch.setattr(gateway.requests, "request", Mock(return_value=response))
    with pytest.raises(gateway.PaymentGatewayError):
        gateway._asaas_request("GET", "/payments")


def test_transport_failure_and_missing_credential(context, monkeypatch):
    request = Mock(side_effect=requests.Timeout("offline"))
    monkeypatch.setattr(gateway.requests, "request", request)
    with pytest.raises(gateway.PaymentGatewayError, match="comunicação"):
        gateway._asaas_request("GET", "/payments")
    context.config["ASAAS_API_KEY"] = ""
    request.reset_mock()
    with pytest.raises(gateway.PaymentGatewayError, match="não configurado"):
        gateway._asaas_request("GET", "/payments")
    request.assert_not_called()


def test_base_url_configuration(context):
    context.config["ASAAS_SANDBOX"] = False
    assert gateway._asaas_base_url() == "https://api.asaas.com/v3"
    context.config["ASAAS_BASE_URL"] = "https://billing.example.test/v3/"
    assert gateway._asaas_base_url() == "https://billing.example.test/v3"


def test_customer_reuse_and_missing_provider_id(monkeypatch):
    monkeypatch.setattr(gateway, "_asaas_customer_payload", lambda *_: {"externalReference": "customer"})
    request = Mock(return_value={})
    monkeypatch.setattr(gateway, "_asaas_request", request)
    monkeypatch.setattr(gateway, "_asaas_find_customer", lambda *_: "existing")
    assert gateway._asaas_customer_id(None) == "existing"
    request.assert_not_called()
    monkeypatch.setattr(gateway, "_asaas_find_customer", lambda *_: None)
    with pytest.raises(gateway.PaymentGatewayError, match="ID do cliente"):
        gateway._asaas_customer_id(None)


@pytest.mark.parametrize("failure", ["method", "missing_id", "qr"])
def test_payment_creation_errors_and_qr_recovery(context, monkeypatch, failure):
    monkeypatch.setattr(gateway, "_asaas_customer_id", lambda *_: "customer")
    transaction = SimpleNamespace(id=1, valor=10, descricao="Synthetic bill")
    request = Mock(return_value={})
    if failure == "qr":
        request.side_effect = [{"id": "payment", "status": "PENDING"}, gateway.PaymentGatewayError("QR unavailable")]
    monkeypatch.setattr(gateway, "_asaas_request", request)
    if failure == "method":
        with pytest.raises(ValueError, match="Forma de pagamento"):
            gateway._generate_asaas_payment(transaction, "invalid", datetime(2026, 1, 1))
        request.assert_not_called()
    elif failure == "missing_id":
        with pytest.raises(gateway.PaymentGatewayError, match="ID da cobrança"):
            gateway._generate_asaas_payment(transaction, "pix", datetime(2026, 1, 1))
    else:
        result = gateway._generate_asaas_payment(transaction, "pix", datetime(2026, 1, 1))
        assert result.provider_id == "payment"
        assert result.payload is None
        assert result.status == "pending"


def test_due_date_fallback():
    assert gateway._parse_due_date(None) == date.today().isoformat()


@pytest.mark.parametrize("changes,kwargs", [({}, {"gateway": "invalid"}), ({}, {"method": "invalid"}), ({"tipo": "despesa"}, {}), ({"status": "cancelado"}, {})])
def test_invalid_payment_is_rejected_before_any_configuration_lookup(changes, kwargs):
    transaction = SimpleNamespace(**(dict(tipo="receita", status="pendente") | changes))
    with pytest.raises(ValueError):
        gateway.generate_payment(transaction, **kwargs)
