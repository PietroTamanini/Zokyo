"""Privacy forms reject malformed dates/counts without modifying audit history."""
from datetime import datetime

import pytest
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import (
    DataSubjectRequest,
    Organization,
    PlatformSetting,
    PrivacyIncident,
    PrivacyIncidentRevision,
)
from app.routes.privacy import _approved_policy_url, _incident_timestamp


@pytest.fixture
def setup():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Privacy", slug="privacy-boundaries"))
        db.session.add(DataSubjectRequest(id=1, organization_id=1, request_type="access", status="open"))
        db.session.commit()
    client = platform_client(app, "privacy-boundaries-csrf")
    yield app, client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, path, data):
    return client.post(path, data=data, headers={"X-CSRFToken": "privacy-boundaries-csrf"})


@pytest.mark.parametrize("value", ["invalid", "2026-01-01T12:00:00", "9999-01-01T00:00:00Z", "0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00"])
def test_invalid_incident_dates_are_validation_errors(value):
    with pytest.raises(ValueError):
        _incident_timestamp(value, "Knowledge")


def test_timestamp_normalizes_explicit_timezone():
    assert _incident_timestamp("2026-01-01T12:00:00-03:00", "Knowledge") == datetime(2026, 1, 1, 15)
    assert _incident_timestamp("", "Knowledge") is None


@pytest.mark.parametrize("count", ["invalid", "-1", str(2**31), str(10**100)])
def test_invalid_affected_count_creates_no_incident_or_revision(setup, count):
    app, client = setup
    assert post(client, "/privacidade/incidentes", dict(title="Synthetic", description="Synthetic incident", severity="medium", affected_subjects=count)).status_code == 302
    with app.app_context():
        assert PrivacyIncident.query.count() == 0
        assert PrivacyIncidentRevision.query.count() == 0


def test_maximum_portable_incident_count_is_accepted(setup):
    app, client = setup
    assert post(client, "/privacidade/incidentes", dict(title="Synthetic", description="Synthetic incident", severity="medium", affected_subjects=str(2**31-1))).status_code == 302
    with app.app_context():
        assert PrivacyIncident.query.one().affected_subjects == 2**31-1
        assert PrivacyIncidentRevision.query.count() == 1


def test_incident_create_with_invalid_timestamp_is_rejected_without_audit_revision(setup):
    app, client = setup
    response = post(client, "/privacidade/incidentes", {
        "title": "Synthetic", "description": "Incident description",
        "severity": "medium", "known_at": "not-a-date",
    })
    assert response.status_code == 302
    with app.app_context():
        assert PrivacyIncident.query.count() == 0
        assert PrivacyIncidentRevision.query.count() == 0


@pytest.mark.parametrize("url", ["", "http://example.test/policy", "https://[invalid"])
def test_published_privacy_policy_with_invalid_target_fails_closed(setup, url):
    app, client = setup
    with app.app_context():
        PlatformSetting.set_value("privacy.policy_published", "true")
        PlatformSetting.set_value("privacy.privacy_policy_url", url)
        db.session.commit()
    assert client.get("/privacidade/politica").status_code == 503


@pytest.mark.parametrize("change", [{"status": "invalid"}, {"severity": "invalid"}, {"known_at": "invalid"}])
def test_incident_update_validation_preserves_record(setup, change):
    app, client = setup
    with app.app_context():
        db.session.add(PrivacyIncident(id=1, title="Synthetic", description="Synthetic incident", severity="medium", status="open"))
        db.session.commit()
    assert post(client, "/privacidade/incidentes/1", dict(status="investigating", severity="high") | change).status_code == 302
    with app.app_context():
        incident = db.session.get(PrivacyIncident, 1)
        assert incident.status == "open"
        assert incident.severity == "medium"
        assert PrivacyIncidentRevision.query.count() == 0


@pytest.mark.parametrize("change", [{"status": "invalid"}, {"delivered_at": "invalid"}, {"response_channel": "invalid"}, {"identity_verified": "1", "identity_method": "invalid"}])
def test_request_update_validation_preserves_open_request(setup, change):
    app, client = setup
    assert post(client, "/privacidade/solicitacoes/1", {"status": "in_progress"} | change).status_code == 302
    with app.app_context():
        assert db.session.get(DataSubjectRequest, 1).status == "open"


@pytest.mark.parametrize("value", ["http://example.test/policy", "https://user@example.test", "https://example.test/a b", "https://[invalid", "", "javascript:alert(1)"])
def test_unapproved_policy_url_is_rejected(value):
    assert _approved_policy_url(value) is False
