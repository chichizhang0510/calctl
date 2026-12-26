"""Application service layer: calendar operations over an EventStore."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from secrets import token_hex
from typing import TYPE_CHECKING

from .conflict import find_conflicts, find_pair_conflicts
from .errors import ConflictError, InvalidInputError, NotFoundError
from .models import Event
from .recurrence import occurrence_dates, resolve_recurrence
from .timeutil import (
    ensure_same_day,
    normalize_time,
    parse_date,
    validate_duration,
    week_bounds,
)

if TYPE_CHECKING:
    from .store import EventStore


class CalendarService:
    """Business logic for creating, querying, and mutating calendar events."""

    def __init__(self, store: EventStore):
        self.store = store

    def add_event(
        self,
        title: str,
        date_str: str,
        time_str: str,
        duration: int,
        description: str | None = None,
        location: str | None = None,
        *,
        force: bool = False,
        repeat: str | None = None,
        count: int = 1,
    ) -> list[Event]:
        """Create one event or a recurring series.

        Raises:
            InvalidInputError: validation failure
            ConflictError: overlap with existing (or within-series) events
        """
        title = (title or "").strip()
        if not title:
            raise InvalidInputError("Title is required")

        start_date = parse_date(date_str)
        start_time = normalize_time(time_str)
        duration_min = validate_duration(duration)
        now = datetime.now()

        step, occurrence_count = resolve_recurrence(repeat, count)
        dates = occurrence_dates(start_date, step, occurrence_count)
        series_id = self._new_series_id() if occurrence_count > 1 else None

        new_events: list[Event] = []
        for occurrence_date in dates:
            event = Event(
                id=self._new_event_id(),
                title=title,
                description=(description.strip() if description else None),
                date=occurrence_date,
                start_time=start_time,
                duration_min=duration_min,
                location=(location.strip() if location else None),
                create_at=now,
                update_at=now,
                series_id=series_id,
            )
            ensure_same_day(event.start_dt(), event.end_dt())
            new_events.append(event)

        if not force:
            conflicts = find_pair_conflicts(
                new_events,
                self.store.list_all(),
                check_internal=True,
            )
            if conflicts:
                lines = ["Event conflicts with existing events:"]
                for new_event, other in conflicts:
                    lines.append(
                        f'- New "{new_event.title}" on {new_event.date.isoformat()} '
                        f'({new_event.start_time}-{new_event.end_dt().strftime("%H:%M")}) '
                        f'conflicts with "{other.title}" '
                        f'({other.start_time}-{other.end_dt().strftime("%H:%M")})'
                    )
                lines.append("Use --force to schedule anyway.")
                raise ConflictError("\n".join(lines))

        self.store.add_many(new_events)
        return new_events

    def list_events(
        self,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
        today_only: bool = False,
        week: bool = False,
        all_events: bool = False,
    ) -> list[Event]:
        """List events filtered by day, week, range, or the full store.

        With no filters, returns upcoming events (``date >= today``).
        Pass ``all_events=True`` to include history.
        """
        events = self.store.list_all()
        today = date.today()

        if all_events:
            return list(events)

        if today_only:
            return [event for event in events if event.date == today]

        if week:
            week_start, week_end = week_bounds(today)
            return [
                event
                for event in events
                if week_start <= event.date <= week_end
            ]

        if from_date is not None or to_date is not None:
            lower = from_date if from_date is not None else date.min
            upper = to_date if to_date is not None else date.max
            if lower > upper:
                raise InvalidInputError("--from date must be on or before --to date")
            return [event for event in events if lower <= event.date <= upper]

        return [event for event in events if event.date >= today]

    def show_event(self, event_id: str) -> Event:
        event = self.store.get_by_id(event_id)
        if event is None:
            raise NotFoundError(f"Event with id {event_id} not found")
        return event

    def show_event_with_conflicts(self, event_id: str) -> tuple[Event, list[Event]]:
        event = self.show_event(event_id)
        conflicts = find_conflicts(event, self.store.list_all())
        return event, conflicts

    def delete_event(self, event_id: str) -> Event:
        event = self.store.get_by_id(event_id)
        if event is None:
            raise NotFoundError(f"Event {event_id} not found")

        ok = self.store.delete_by_id(event_id)
        if not ok:
            raise NotFoundError(f"Event {event_id} not found")
        return event

    def get_events_on_date(self, date_str: str) -> list[Event]:
        target = parse_date(date_str)
        return [event for event in self.store.list_all() if event.date == target]

    def delete_on_date(self, date_str: str) -> int:
        target = parse_date(date_str)
        return self.store.delete_by_date(target.isoformat())

    def parse_date(self, value: str) -> date:
        """Public wrapper used by the CLI for date flags."""
        return parse_date(value)

    def parse_date_public(self, value: str) -> date:
        """Alias kept for CLI / test compatibility."""
        return parse_date(value)

    def edit_event(
        self,
        event_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        date_str: str | None = None,
        time_str: str | None = None,
        duration: int | None = None,
        location: str | None = None,
        force: bool = False,
    ) -> tuple[Event, dict[str, tuple[object, object]]]:
        """Edit fields on an existing event.

        Conflict checks skip the event being edited (same id). Pass
        ``force=True`` to allow overlaps with other events.
        """
        old = self.show_event(event_id)

        if all(
            value is None
            for value in (title, description, date_str, time_str, duration, location)
        ):
            raise InvalidInputError("No fields provided to edit")

        new_title = old.title if title is None else title.strip()
        if title is not None and not new_title:
            raise InvalidInputError("Title cannot be empty")

        new_desc = (
            old.description
            if description is None
            else (description.strip() if description else None)
        )
        new_loc = (
            old.location if location is None else (location.strip() if location else None)
        )
        new_date = old.date if date_str is None else parse_date(date_str)
        new_time = old.start_time if time_str is None else normalize_time(time_str)
        new_dur = old.duration_min if duration is None else validate_duration(duration)

        updated = replace(
            old,
            title=new_title,
            description=new_desc,
            date=new_date,
            start_time=new_time,
            duration_min=new_dur,
            location=new_loc,
            update_at=datetime.now(),
        )
        ensure_same_day(updated.start_dt(), updated.end_dt())

        if not force:
            conflicts = find_conflicts(updated, self.store.list_all())
            if conflicts:
                lines = ["Edit would create conflicts with:"]
                for conflict in conflicts:
                    lines.append(
                        f'- {conflict.id} "{conflict.title}" '
                        f'({conflict.start_time}-{conflict.end_dt().strftime("%H:%M")})'
                    )
                lines.append("Use --force to save anyway.")
                raise ConflictError("\n".join(lines))

        self.store.update(updated)

        changes: dict[str, tuple[object, object]] = {}

        def add_change(field: str, before: object, after: object) -> None:
            if before != after:
                changes[field] = (before, after)

        add_change("title", old.title, updated.title)
        add_change("description", old.description, updated.description)
        add_change("date", old.date.isoformat(), updated.date.isoformat())
        add_change("start_time", old.start_time, updated.start_time)
        add_change("duration_min", old.duration_min, updated.duration_min)
        add_change("location", old.location, updated.location)
        return updated, changes

    def search_events(self, query: str, *, title_only: bool = False) -> list[Event]:
        needle = (query or "").strip().lower()
        if not needle:
            raise InvalidInputError("Search query cannot be empty")

        def haystack(event: Event) -> str:
            if title_only:
                return (event.title or "").lower()
            parts = [
                event.id,
                event.title or "",
                event.description or "",
                event.location or "",
                event.date.isoformat(),
                event.start_time,
                str(event.duration_min),
            ]
            return " ".join(parts).lower()

        matched = [event for event in self.store.list_all() if needle in haystack(event)]
        matched.sort(key=lambda event: (event.date.isoformat(), event.start_time, event.id))
        return matched

    def agenda_day(self, day: date) -> list[Event]:
        events = [event for event in self.store.list_all() if event.date == day]
        events.sort(key=lambda event: (event.start_time, event.id))
        return events

    def agenda_week(self, anchor: date | None = None) -> dict[date, list[Event]]:
        if anchor is None:
            anchor = date.today()
        week_start, _week_end = week_bounds(anchor)
        week: dict[date, list[Event]] = {}
        for offset in range(7):
            day = week_start + timedelta(days=offset)
            week[day] = self.agenda_day(day)
        return week

    def _new_event_id(self) -> str:
        # 8 hex chars → 32 bits of entropy; collision checked at persist time
        return f"evt-{token_hex(4)}"

    def _new_series_id(self) -> str:
        return f"ser-{token_hex(4)}"

    # Compatibility wrappers kept for unit tests and older call sites.
    def _parse_date(self, value: str) -> date:
        return parse_date(value)

    def _normalize_time(self, value: str) -> str:
        return normalize_time(value)

    def _validate_duration(self, duration: int) -> int:
        return validate_duration(duration)
