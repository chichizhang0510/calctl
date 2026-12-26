"""Unit tests for date/time validation helpers."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from calctl.errors import InvalidInputError
from calctl.timeutil import (
    normalize_time,
    parse_date,
    validate_duration,
    week_bounds,
)


class TestParseDate:
    def test_valid_iso(self):
        assert parse_date("2027-02-10") == date(2027, 2, 10)

    def test_leap_day(self):
        assert parse_date("2028-02-29") == date(2028, 2, 29)

    def test_rejects_impossible_leap_day(self):
        with pytest.raises(InvalidInputError, match="Invalid date"):
            parse_date("2027-02-29")

    def test_rejects_empty(self):
        with pytest.raises(InvalidInputError):
            parse_date("")

    def test_rejects_slash_format(self):
        with pytest.raises(InvalidInputError):
            parse_date("02/10/2027")


class TestNormalizeTime:
    def test_pads_hour(self):
        assert normalize_time("9:05") == "09:05"

    def test_midnight(self):
        assert normalize_time("00:00") == "00:00"

    def test_end_of_day(self):
        assert normalize_time("23:59") == "23:59"

    def test_rejects_24(self):
        with pytest.raises(InvalidInputError):
            normalize_time("24:00")

    def test_rejects_ampm(self):
        with pytest.raises(InvalidInputError):
            normalize_time("2:30pm")


class TestValidateDuration:
    def test_min_and_max(self):
        assert validate_duration(1) == 1
        assert validate_duration(1440) == 1440

    def test_rejects_zero_and_negative(self):
        with pytest.raises(InvalidInputError):
            validate_duration(0)
        with pytest.raises(InvalidInputError):
            validate_duration(-5)

    def test_rejects_too_large(self):
        with pytest.raises(InvalidInputError):
            validate_duration(1441)


class TestWeekBounds:
    def test_sunday_start_for_saturday(self):
        # 2027-02-13 is a Saturday
        start, end = week_bounds(date(2027, 2, 13), week_starts_on="sunday")
        assert start == date(2027, 2, 7)  # Sunday
        assert end == date(2027, 2, 13)

    def test_monday_start(self):
        start, end = week_bounds(date(2027, 2, 10), week_starts_on="monday")
        assert start == date(2027, 2, 8)  # Monday
        assert end - start == timedelta(days=6)
