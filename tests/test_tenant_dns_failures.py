"""DNS provisioning contracts with simulated Cloudflare responses only."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from app import create_app
from app.services import tenant_provisioning as dns


@pytest.fixture
def app():
    app = create_app("development")
    app.config.update(TESTING=True, TENANT_DNS_MODE="cloudflare", CLOUDFLARE_API_TOKEN="test-token", CLOUDFLARE_ZONE_ID="test-zone", TENANT_DNS_TARGET="192.0.2.1")
    return app


@pytest.mark.parametrize("function", [dns.sync_tenant_dns, dns.verify_tenant_domain])
@pytest.mark.parametrize("mode,credentials,expected", [("wildcard", True, "active"), ("manual", True, "manual"), ("cloudflare", False, "manual")])
def test_dns_configuration_states(app, function, mode, credentials, expected):
    app.config["TENANT_DNS_MODE"] = mode
    if not credentials:
        app.config["CLOUDFLARE_API_TOKEN"] = ""
    organization = SimpleNamespace(custom_domain="tenant.example.test")
    with app.app_context():
        assert function(organization) is (expected == "active")
    assert organization.dns_status == expected
    assert bool(organization.dns_last_error) is (expected != "active")


@pytest.mark.parametrize("function", [dns.sync_tenant_dns, dns.verify_tenant_domain])
def test_dns_transport_failure_is_recorded(app, monkeypatch, function):
    monkeypatch.setattr(dns.requests, "get", Mock(side_effect=requests.Timeout("timeout")))
    organization = SimpleNamespace(custom_domain="tenant.example.test")
    with app.app_context():
        assert function(organization) is False
    assert organization.dns_status == "error"
    assert organization.dns_last_error == "timeout"


@pytest.mark.parametrize("records,status", [([], "pending"), ([{"id": "record"}], "active")])
def test_verify_dns_presence(app, monkeypatch, records, status):
    response = Mock()
    response.json.return_value = {"result": records}
    request = Mock(return_value=response)
    monkeypatch.setattr(dns.requests, "get", request)
    organization = SimpleNamespace(custom_domain="tenant.example.test")
    with app.app_context():
        assert dns.verify_tenant_domain(organization, hostname="override.example.test") is (status == "active")
    assert organization.dns_status == status
    assert request.call_args.kwargs["params"]["name"] == "override.example.test"


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("success", [False, True])
def test_cloudflare_creates_or_updates_record(monkeypatch, existing, success):
    lookup = Mock()
    lookup.json.return_value = {"result": [{"id": "existing"}] if existing else []}
    response = Mock()
    response.json.return_value = {"success": success, "errors": ["rejected"]}
    monkeypatch.setattr(dns.requests, "get", Mock(return_value=lookup))
    put = Mock(return_value=response)
    post = Mock(return_value=response)
    monkeypatch.setattr(dns.requests, "put", put)
    monkeypatch.setattr(dns.requests, "post", post)
    if success:
        dns._upsert_cloudflare_record("test-token", "zone", "tenant.example.test", "example.test")
    else:
        with pytest.raises(requests.RequestException, match="rejected"):
            dns._upsert_cloudflare_record("test-token", "zone", "tenant.example.test", "example.test")
    called, unused = (put, post) if existing else (post, put)
    called.assert_called_once()
    unused.assert_not_called()
    assert called.call_args.kwargs["json"]["type"] == "CNAME"
    assert called.call_args.kwargs["json"]["name"] == "tenant.example.test"


def test_successful_dns_sync(app, monkeypatch):
    upsert = Mock()
    monkeypatch.setattr(dns, "_upsert_cloudflare_record", upsert)
    organization = SimpleNamespace(custom_domain="tenant.example.test")
    with app.app_context():
        assert dns.sync_tenant_dns(organization, "sub.example.test")
    assert organization.dns_status == "active"
    assert organization.dns_last_error is None
    assert upsert.call_args.args[2] == "sub.example.test"


@pytest.mark.parametrize("target,expected", [("192.0.2.1", "A"), ("2001:db8::1", "AAAA"), ("example.test", "CNAME")])
def test_dns_record_type(target, expected):
    assert dns._record_type(target) == expected


def test_configuration_outside_application_context():
    assert dns._config_value("TENANT_DNS_MODE") is None
