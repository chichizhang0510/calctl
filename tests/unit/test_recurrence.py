"""Unit tests for recurrence expansion."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from calctl.errors import InvalidInputError
from calctl.recurrence import occurrence_dates, resolve_recurrence


class TestResolveRecurrence:
    def test_none_repeat_forces_single(self):
        step, count = resolve_recurrence(None, 99)
        assert step == timedelta(days=0)
        assert count == 1

    def test_daily(self):
        step, count = resolve_recurrence("daily", 5)
        assert step == timedelta(days=1)
        assert count == 5

    def test_weekly(self):
        step, count = resolve_recurrence("weekly", 3)
        assert step == timedelta(weeks=1)
        assert count == 3

    def test_rejects_bad_repeat(self):
        with pytest.raises(InvalidInputError):
            resolve_recurrence("monthly", 2)

    def test_rejects_non_positive_count(self):
        with pytest.raises(InvalidInputError):
            resolve_recurrence("daily", 0)

    def test_rejects_excessive_count(self):
        with pytest.raises(InvalidInputError):
            resolve_recurrence("daily", 500)


class TestOccurrenceDates:
    def test_daily_sequence(self):
        dates = occurrence_dates(date(2027, 2, 10), timedelta(days=1), 3)
        assert dates == [
            date(2027, 2, 10),
            date(2027, 2, 11),
            date(2027, 2, 12),
        ]
