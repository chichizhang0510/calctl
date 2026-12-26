"""Date and time parsing / validation helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .config import MAX_DURATION_MINUTES
from .errors import InvalidInputError


def parse_date(value: str | None) -> date:
    """Parse a ``YYYY-MM-DD`` date string.

    Raises:
        InvalidInputError: empty, malformed, or impossible calendar date.
    """
    raw = (value or "").strip()
    if not raw:
        raise InvalidInputError('Invalid date format "" (expected YYYY-MM-DD)')
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidInputError(
            f'Invalid date format "{raw}" (expected YYYY-MM-DD)'
        ) from None


def normalize_time(value: str | None) -> str:
    """Parse and normalize a 24-hour ``HH:MM`` time string.

    Accepts zero-padded and unpadded hours (``9:05`` → ``09:05``).
    Rejects ``24:00``, seconds, and 12-hour am/pm forms.
    """
    raw = (value or "").strip()
    if not raw:
        raise InvalidInputError(
            'Invalid time format "" (expected HH:MM 24-hour)'
        )
    try:
        parsed = datetime.strptime(raw, "%H:%M")
    except ValueError:
        raise InvalidInputError(
            f'Invalid time format "{raw}" (expected HH:MM 24-hour)'
        ) from None
    return parsed.strftime("%H:%M")


def validate_duration(duration: int | None) -> int:
    """Validate a positive duration in minutes."""
    if duration is None:
        raise InvalidInputError("Duration is required")
    if not isinstance(duration, int) or isinstance(duration, bool):
        raise InvalidInputError("Duration must be a positive integer (minutes)")
    if duration <= 0:
        raise InvalidInputError("Duration must be a positive integer (minutes)")
    if duration > MAX_DURATION_MINUTES:
        raise InvalidInputError("Duration is too large")
    return duration


def week_bounds(anchor: date, *, week_starts_on: str = "sunday") -> tuple[date, date]:
    """Return inclusive ``(week_start, week_end)`` for the week containing *anchor*."""
    if week_starts_on == "monday":
        days_since_start = anchor.weekday()  # Mon=0
    else:
        # Sunday-start week (default)
        days_since_start = (anchor.weekday() + 1) % 7
    week_start = anchor - timedelta(days=days_since_start)
    week_end = week_start + timedelta(days=6)
    return week_start, week_end


def ensure_same_day(start: datetime, end: datetime) -> None:
    """Reject intervals that cross a calendar midnight boundary."""
    if end.date() != start.date():
        raise InvalidInputError("Event cannot cross midnight (duration too long)")
