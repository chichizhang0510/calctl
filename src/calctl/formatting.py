"""Human-readable and JSON output formatters."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from .models import Event


def event_to_dict(event: Event) -> dict[str, Any]:
    """Serialize an event for public JSON output."""
    payload: dict[str, Any] = {
        "id": event.id,
        "title": event.title,
        "description": event.description,
        "date": event.date.isoformat(),
        "start_time": event.start_time,
        "duration_min": event.duration_min,
        "location": event.location,
        "created_at": event.create_at.isoformat(),
        "updated_at": event.update_at.isoformat(),
    }
    series_id = getattr(event, "series_id", None)
    if isinstance(series_id, str) and series_id:
        payload["series_id"] = series_id
    return payload


def events_to_json(events: list[Event]) -> str:
    """Pretty-print a list of events as JSON."""
    return json.dumps(
        [event_to_dict(event) for event in events],
        indent=2,
        ensure_ascii=False,
    )


def format_event_table(events: list[Event]) -> str:
    """Render events as an aligned ID/date/time/duration/title table."""
    headers = ["ID", "Date", "Time", "Duration", "Title"]
    rows = [
        [
            event.id,
            event.date.isoformat(),
            event.start_time,
            f"{event.duration_min} min",
            event.title,
        ]
        for event in events
    ]
    return _format_table(headers, rows)


def format_search_table(events: list[Event]) -> str:
    """Render search hits (duration as raw minutes for compact scanning)."""
    headers = ["ID", "Date", "Time", "Duration", "Title"]
    rows = [
        [
            event.id,
            event.date.isoformat(),
            event.start_time,
            str(event.duration_min),
            event.title,
        ]
        for event in events
    ]
    return _format_table(headers, rows)


def format_day_agenda(day: date, events: list[Event]) -> str:
    """Render a single-day agenda block."""
    lines = [
        f"{day.isoformat()} - Agenda",
        f"Total: {len(events)} event(s)",
        "-" * 60,
    ]
    if not events:
        lines.append("Free")
        return "\n".join(lines)

    for event in events:
        lines.append(
            f"{event.start_time} -> {event.end_dt().strftime('%H:%M')}  {event.title}"
        )
    return "\n".join(lines)


def format_week_agenda(week: dict[date, list[Event]]) -> str:
    """Render a Sunday–Saturday agenda spanning *week*."""
    dates = sorted(week.keys())
    week_start = dates[0]
    week_end = dates[-1]
    lines = [
        f"Week Agenda ({week_start.isoformat()} ~ {week_end.isoformat()})",
        "=" * 60,
        f"Total: {sum(len(v) for v in week.values())} event(s)",
        "",
    ]
    for day in dates:
        day_events = week[day]
        lines.append(f"{day.isoformat()} ({len(day_events)} event(s))")
        if not day_events:
            lines.append("  Free")
        else:
            for event in day_events:
                lines.append(
                    f"  {event.start_time}->{event.end_dt().strftime('%H:%M')}  "
                    f"{event.title}"
                )
        lines.append("")
    return "\n".join(lines)


def format_event_detail(event: Event) -> str:
    """Render a multi-line event detail card."""
    return "\n".join(
        [
            f"ID: {event.id}",
            f"Title: {event.title}",
            f"Description: {event.description or '-'}",
            f"Date: {event.date.isoformat()}",
            f"Start: {event.start_time}",
            f"End: {event.end_dt().strftime('%H:%M')}",
            f"Duration: {event.duration_min} min",
            f"Location: {event.location or '-'}",
            f"Created: {event.create_at.isoformat()}",
            f"Updated: {event.update_at.isoformat()}",
        ]
    )


def _format_table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def fmt_row(cells: list[str]) -> str:
        return "  ".join(cells[i].ljust(widths[i]) for i in range(len(cells)))

    lines = [fmt_row(headers), "  ".join("-" * width for width in widths)]
    lines.extend(fmt_row(row) for row in rows)
    return "\n".join(lines)
