"""Domain models for calctl.

These types represent valid calendar domain objects and contain no I/O
or CLI concerns. Timestamps are naive local datetimes by design: calctl
is a personal local calendar without timezone conversion.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


@dataclass(frozen=True, slots=True)
class Event:
    """Immutable calendar event.

    Time range is a half-open interval ``[start_dt(), end_dt())`` on a
    single local calendar day. Events that would cross midnight are
    rejected by the service layer.

    Field names ``create_at`` / ``update_at`` are kept for on-disk and
    test compatibility; public JSON output maps them to ``created_at`` /
    ``updated_at``.
    """

    id: str
    title: str
    description: str | None
    date: date
    start_time: str  # normalized HH:MM (24-hour)
    duration_min: int
    location: str | None
    create_at: datetime
    update_at: datetime
    series_id: str | None = None  # shared id for recurring occurrences

    def start_dt(self) -> datetime:
        """Return the event start as a local datetime."""
        hour, minute = (int(part) for part in self.start_time.split(":", 1))
        return datetime.combine(self.date, time(hour=hour, minute=minute))

    def end_dt(self) -> datetime:
        """Return the event end as a local datetime (exclusive bound)."""
        return self.start_dt() + timedelta(minutes=self.duration_min)

    def crosses_midnight(self) -> bool:
        """True when the computed end falls on a later calendar day."""
        return self.end_dt().date() != self.date

    @property
    def created_at(self) -> datetime:
        """Alias for create_at (preferred public name)."""
        return self.create_at

    @property
    def updated_at(self) -> datetime:
        """Alias for update_at (preferred public name)."""
        return self.update_at
