"""Recurring event expansion helpers."""

from __future__ import annotations

from datetime import date, timedelta

from .config import MAX_RECURRENCE_COUNT
from .errors import InvalidInputError

REPEAT_DAILY = "daily"
REPEAT_WEEKLY = "weekly"
SUPPORTED_REPEATS = frozenset({REPEAT_DAILY, REPEAT_WEEKLY})


def resolve_recurrence(
    repeat: str | None,
    count: int | None,
) -> tuple[timedelta, int]:
    """Validate recurrence options and return ``(step, occurrence_count)``.

    When *repeat* is ``None``, a single occurrence is produced regardless of
    *count* (except that an explicitly non-positive count still errors when
    a repeat rule is present).
    """
    if repeat is None:
        return timedelta(days=0), 1

    if repeat not in SUPPORTED_REPEATS:
        raise InvalidInputError('--repeat must be "daily" or "weekly"')

    if count is None or count <= 0:
        raise InvalidInputError("--count must be a positive integer")

    if count > MAX_RECURRENCE_COUNT:
        raise InvalidInputError(
            f"--count cannot exceed {MAX_RECURRENCE_COUNT}"
        )

    step = timedelta(days=1) if repeat == REPEAT_DAILY else timedelta(weeks=1)
    return step, count


def occurrence_dates(start: date, step: timedelta, count: int) -> list[date]:
    """Expand *count* occurrence dates beginning at *start*."""
    return [start + (step * index) for index in range(count)]
