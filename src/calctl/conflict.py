"""Conflict / overlap detection for calendar events.

Events use half-open intervals ``[start, end)`` on the same local date.
Touching endpoints (one ends exactly when another starts) do not conflict.
"""

from __future__ import annotations

from .models import Event


def overlaps(a: Event, b: Event) -> bool:
    """Return True when two distinct events have overlapping time ranges."""
    if a.id == b.id:
        return False
    if a.date != b.date:
        return False
    return a.start_dt() < b.end_dt() and b.start_dt() < a.end_dt()


def find_conflicts(candidate: Event, others: list[Event]) -> list[Event]:
    """Return events from *others* that overlap *candidate*, sorted stably."""
    hits = [other for other in others if overlaps(candidate, other)]
    hits.sort(key=lambda e: (e.date.isoformat(), e.start_time, e.id))
    return hits


def find_pair_conflicts(
    candidates: list[Event],
    existing: list[Event],
    *,
    check_internal: bool = True,
) -> list[tuple[Event, Event]]:
    """Return ``(new, conflicting)`` pairs for external and optional internal overlaps."""
    pairs: list[tuple[Event, Event]] = []

    for candidate in candidates:
        for other in existing:
            if overlaps(candidate, other):
                pairs.append((candidate, other))

    if check_internal:
        for i, left in enumerate(candidates):
            for right in candidates[i + 1 :]:
                if overlaps(left, right):
                    pairs.append((left, right))

    return pairs
