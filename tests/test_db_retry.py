import pytest
from sqlalchemy.exc import OperationalError

from app.utils import db_retry


def _operational_error(code):
    return OperationalError("UPDATE sample", {}, Exception(code, "test failure"))


def test_retry_mysql_deadlock_replays_handler_after_rollback(monkeypatch):
    rollbacks = []
    sleeps = []
    calls = []
    monkeypatch.setattr(db_retry.db.session, "rollback", lambda: rollbacks.append(True))
    monkeypatch.setattr(db_retry.time, "sleep", sleeps.append)

    @db_retry.retry_mysql_deadlock()
    def handler(value):
        calls.append(value)
        if len(calls) == 1:
            raise _operational_error(1213)
        return "committed"

    assert handler("safe") == "committed"
    assert calls == ["safe", "safe"]
    assert len(rollbacks) == 1
    assert sleeps == [0.01]


def test_retry_mysql_deadlock_does_not_retry_other_operational_errors(monkeypatch):
    rollbacks = []
    calls = []
    monkeypatch.setattr(db_retry.db.session, "rollback", lambda: rollbacks.append(True))

    @db_retry.retry_mysql_deadlock()
    def handler():
        calls.append(True)
        raise _operational_error(1062)

    with pytest.raises(OperationalError):
        handler()
    assert len(calls) == 1
    assert len(rollbacks) == 1


def test_retry_mysql_deadlock_stops_after_configured_attempts(monkeypatch):
    rollbacks = []
    calls = []
    sleeps = []
    monkeypatch.setattr(db_retry.db.session, "rollback", lambda: rollbacks.append(True))
    monkeypatch.setattr(db_retry.time, "sleep", sleeps.append)

    @db_retry.retry_mysql_deadlock(max_attempts=2)
    def handler():
        calls.append(True)
        raise _operational_error(1205)

    with pytest.raises(OperationalError):
        handler()
    assert len(calls) == 2
    assert len(rollbacks) == 2
    assert sleeps == [0.01]


def test_retry_mysql_deadlock_rejects_invalid_attempt_count():
    with pytest.raises(ValueError, match="at least one"):
        db_retry.retry_mysql_deadlock(max_attempts=0)


@pytest.mark.parametrize("error", [
    OperationalError("sql", {}, Exception("not a database code")),
    OperationalError("sql", {}, Exception()),
])
def test_deadlock_classifier_rejects_missing_or_non_numeric_codes(error):
    assert db_retry._is_retryable_deadlock(error) is False
