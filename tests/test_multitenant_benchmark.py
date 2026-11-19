from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

from scripts import benchmark_multitenant as benchmark


def test_validate_database_url_accepts_only_explicit_local_disposable_schema(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    url = benchmark.validate_database_url(
        "mysql+pymysql://tester:secret@127.0.0.1:3306/zokyo_bench_12345678",  # pragma: allowlist secret
        "zokyo_bench_",
    )
    assert url.database == "zokyo_bench_12345678"


@pytest.mark.parametrize(
    "database_url,prefix",
    [
        (None, "zokyo_bench_"),
        ("sqlite:///zokyo_bench_12345678.db", "zokyo_bench_"),
        ("mysql+pymysql://tester:secret@example.com/zokyo_bench_12345678", "zokyo_bench_"),
        ("mysql+pymysql://tester:secret@127.0.0.1/zokyo", "zokyo_bench_"),
        ("mysql+pymysql://tester:secret@127.0.0.1/zokyo_bench_12345678", "invalid_"),
    ],
)
def test_validate_database_url_rejects_unsafe_targets(database_url, prefix):
    with pytest.raises(ValueError):
        benchmark.validate_database_url(database_url, prefix)


def test_benchmark_login_and_requests_share_the_supplied_csrf_token():
    app = Flask(__name__)
    app.secret_key = "unit-test-session-key"  # pragma: allowlist secret
    client = app.test_client()
    user = {"id": 12, "name": "Synthetic", "security_version": 3}
    benchmark._login(client, user, "request-specific-csrf")
    with client.session_transaction() as state:
        assert state["_csrf_token"] == "request-specific-csrf"

    response = SimpleNamespace(status_code=200, get_json=lambda silent: {"ok": True})
    mocked_client = Mock()
    mocked_client.open.return_value = response
    result = benchmark._request(
        mocked_client,
        "POST",
        "synthetic_write",
        "/api/synthetic",
        csrf_token="request-specific-csrf",
        json_body={"value": 1},
    )
    assert result["sample"]["ok"] is True
    assert mocked_client.open.call_args.kwargs["headers"] == {"X-CSRFToken": "request-specific-csrf"}


def test_summarize_reports_errors_and_percentiles():
    samples = [
        {"operation": "read", "duration_ms": 10.0, "ok": True},
        {"operation": "read", "duration_ms": 20.0, "ok": False},
    ]
    row = benchmark.summarize(samples)[0]
    assert row["requests"] == 2
    assert row["errors"] == 1
    assert row["error_rate"] == 0.5
    assert row["p50_ms"] == 10.0
    assert row["p95_ms"] == 10.0
