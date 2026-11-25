"""Retry idempotent database request handlers after a MySQL deadlock."""
import time
from functools import wraps

from sqlalchemy.exc import OperationalError

from app.extensions import db


def _is_retryable_deadlock(error: OperationalError) -> bool:
    original = getattr(error, "orig", None)
    args = getattr(original, "args", ())
    return bool(args and args[0] in (1205, 1213, "1205", "1213"))


def retry_mysql_deadlock(max_attempts: int = 3):
    """Retry a database-only handler after InnoDB rolls back its transaction.

    Use only around handlers with no external side effects before commit. A
    deadlock aborts the whole MySQL transaction, so each attempt must rerun
    the handler from its initial reads and writes.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")

    def decorate(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            for attempt in range(max_attempts):  # pragma: no branch - sempre retorna ou relança
                try:
                    return handler(*args, **kwargs)
                except OperationalError as error:
                    if not _is_retryable_deadlock(error) or attempt + 1 == max_attempts:
                        db.session.rollback()
                        raise
                    db.session.rollback()
                    time.sleep(0.01 * (attempt + 1))
        return wrapped

    return decorate
