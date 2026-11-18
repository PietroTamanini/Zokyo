"""Calendar intervals must remain valid at midnight and year boundaries."""
from datetime import datetime, timezone

import pytest

from app.services.financial_analytics import _period_date_range


@pytest.mark.parametrize("month", range(1, 13))
@pytest.mark.parametrize("period", ["hoje", "this_month", "last_month", "this_quarter", "last_quarter", "this_year", "last_year", "unknown"])
def test_calendar_boundaries(period, month):
    now = datetime(2026, month, 15, 14, 30, 45, 123, tzinfo=timezone.utc)
    if period == "hoje":
        expected_start, expected_end = datetime(2026, month, 15), datetime(2026, month, 16)
    elif period in {"this_year", "last_year"}:
        year = 2025 if period == "last_year" else 2026
        expected_start, expected_end = datetime(year, 1, 1), datetime(year + 1, 1, 1)
    else:
        start_month = month
        span = 1
        if "quarter" in period:
            start_month = (month - 1) // 3 * 3 + 1
            span = 3
        index = 2026 * 12 + start_month - 1
        if period.startswith("last_"):
            index -= span
        year, zero_month = divmod(index, 12)
        end_year, end_month = divmod(index + span, 12)
        expected_start = datetime(year, zero_month + 1, 1)
        expected_end = datetime(end_year, end_month + 1, 1)
    assert _period_date_range(period, now) == (expected_start, expected_end)


def test_average_attendance_ignores_incomplete_cancelled_and_negative_durations():
    from types import SimpleNamespace

    from app.services.financial_analytics import average_attendance_time
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def order(status, **kwargs):
        return SimpleNamespace(**(dict(status=status, data_entrada=start, baixada_em=None, data_prev=None) | kwargs))
    orders = [order("entregue", baixada_em=datetime(2026, 1, 3)), order("pronto", data_prev=datetime(2026, 1, 4, tzinfo=timezone.utc)), order("pronto"), order("cancelado"), order("entregue"), order("entregue", baixada_em=datetime(2025, 1, 1)), order("pronto", data_entrada=None), order("recepcao")]
    assert average_attendance_time(orders) == {"dias_medio": 1.67, "total": 3}
    assert average_attendance_time([]) == {"dias_medio": 0, "total": 0, "with_entry": 0}
