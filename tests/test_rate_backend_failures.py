"""Distributed limiter fallback, Redis TTLs, and bounded database retries."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import redis
from flask import Flask
from sqlalchemy.exc import OperationalError

from app.utils import rate_limit as limiter


@pytest.fixture
def context(monkeypatch):
    app = Flask(__name__)
    app.config["REDIS_URL"] = "redis://example.test/0"
    monkeypatch.setattr(limiter, "_api_rate_key", lambda ip: "ar:test")
    monkeypatch.setattr(limiter, "_now", lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))
    with app.app_context():
        yield app
    limiter._redis_client.cache_clear()


@pytest.mark.parametrize("hits,elapsed,expected", [(1, 0, 0), (2, 20, 0), (3, 40, 20), (3, 59, 1)])
def test_redis_limit_and_ttl(context, monkeypatch, hits, elapsed, expected):
    client = Mock()
    client.eval.return_value = hits
    now = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=elapsed)
    monkeypatch.setattr(limiter, "_now", lambda: now)
    connect = Mock(return_value=client)
    monkeypatch.setattr(redis.Redis, "from_url", connect)
    assert limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60) == expected
    assert limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60) == expected
    assert client.eval.call_count == 2
    assert connect.call_count == 1
    assert "192.0.2.1" not in client.eval.call_args.args[2]
    assert client.eval.call_args.args[3] == 62 - elapsed
    assert connect.call_args.kwargs["socket_timeout"] == 1


@pytest.mark.parametrize("error", [redis.ConnectionError("offline"), OSError("offline")])
def test_redis_failure_falls_back_to_database(context, monkeypatch, error):
    monkeypatch.setattr(redis.Redis, "from_url", Mock(side_effect=error))
    monkeypatch.setattr(limiter, "_dialect_name", lambda: "mysql")
    session = Mock()
    query = Mock()
    query.filter_by.return_value.one.return_value = SimpleNamespace(hits=1)
    monkeypatch.setattr(limiter, "db", SimpleNamespace(session=session))
    monkeypatch.setattr(limiter, "ApiRateLimit", Mock(query=query))
    assert limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60) == 0
    session.execute.assert_called_once()
    session.commit.assert_called_once()
    session.expire_all.assert_called_once()


@pytest.mark.parametrize("code,retries", [(1020, 2), (1205, 2), (1213, 2), (9999, 1), (1020, 8)])
def test_mysql_retries_only_transient_errors_and_has_limit(context, monkeypatch, code, retries):
    context.config["REDIS_URL"] = ""
    monkeypatch.setattr(limiter, "_dialect_name", lambda: "mysql")
    error = OperationalError("upsert", {}, Exception(code, "simulated"))
    session = Mock()
    session.execute.side_effect = [error, None] if retries == 2 else error
    query = Mock()
    query.filter_by.return_value.one.return_value = SimpleNamespace(hits=1)
    monkeypatch.setattr(limiter, "db", SimpleNamespace(session=session))
    monkeypatch.setattr(limiter, "ApiRateLimit", SimpleNamespace(query=query))
    sleep = Mock()
    monkeypatch.setattr(limiter, "sleep", sleep)
    if retries == 2:
        assert limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60) == 0
        session.expire_all.assert_called_once()
    else:
        with pytest.raises(OperationalError):
            limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60)
    assert session.execute.call_count == retries
    assert sleep.call_count == (1 if retries == 2 else retries - 1)


@pytest.mark.parametrize("aware", [False, True])
def test_mysql_blocked_retry_after(context, monkeypatch, aware):
    context.config["REDIS_URL"] = ""
    monkeypatch.setattr(limiter, "_dialect_name", lambda: "mariadb")
    started = datetime(2026, 1, 1, tzinfo=timezone.utc) - timedelta(seconds=20)
    query = Mock()
    query.filter_by.return_value.one.return_value = SimpleNamespace(hits=3, janela_inicio=started if aware else started.replace(tzinfo=None))
    monkeypatch.setattr(limiter, "db", SimpleNamespace(session=Mock()))
    monkeypatch.setattr(limiter, "ApiRateLimit", SimpleNamespace(query=query))
    assert limiter.hit_rate_limit("192.0.2.1", "endpoint", 2, 60) == 40


def test_long_endpoint_has_stable_bounded_identifier():
    raw = "endpoint" * 40
    key = limiter._endpoint_key(raw)
    assert key == limiter._endpoint_key(raw)
    assert len(key) <= 100
    assert key != limiter._endpoint_key(raw + "other")
