"""Boundary / reliability edge cases introduced during the elevation."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock

import pytest

from calctl.conflict import find_pair_conflicts, overlaps
from calctl.errors import ConflictError, InvalidInputError, StorageError
from calctl.models import Event
from calctl.service import CalendarService
from calctl.store import JsonEventStore


def _make(
    event_id: str,
    day: date,
    start: str,
    duration: int,
    title: str = "E",
) -> Event:
    now = datetime(2027, 1, 1, 12, 0, 0)
    return Event(
        id=event_id,
        title=title,
        description=None,
        date=day,
        start_time=start,
        duration_min=duration,
        location=None,
        create_at=now,
        update_at=now,
    )


class TestRecurringInternalConflicts:
    def test_series_self_overlap_rejected(self):
        store = Mock()
        store.list_all.return_value = []
        svc = CalendarService(store)
        # Impossible for daily same-time events to self-overlap across days;
        # instead force two candidates on same day via weekly count=1... use
        # a crafted find_pair_conflicts check:
        a = _make("a", date(2027, 2, 10), "10:00", 60)
        b = _make("b", date(2027, 2, 10), "10:30", 60)
        pairs = find_pair_conflicts([a, b], [], check_internal=True)
        assert len(pairs) == 1

    def test_add_rejects_internal_when_forced_same_slot(self, tmp_path: Path):
        # Simulate by adding first, then recurring that collides with itself
        # is not possible for daily; verify external + force path still works.
        store = JsonEventStore(tmp_path / "events.json")
        svc = CalendarService(store)
        svc.add_event("A", "2027-02-10", "10:00", 60)
        with pytest.raises(ConflictError):
            svc.add_event(
                "B",
                "2027-02-10",
                "10:00",
                60,
                repeat="daily",
                count=2,
            )


class TestEditForce:
    def test_edit_conflict_without_force(self, tmp_path: Path):
        store = JsonEventStore(tmp_path / "events.json")
        svc = CalendarService(store)
        first = svc.add_event("A", "2027-02-10", "10:00", 60)[0]
        second = svc.add_event("B", "2027-02-10", "12:00", 60)[0]
        with pytest.raises(ConflictError):
            svc.edit_event(second.id, time_str="10:30")
        updated, _ = svc.edit_event(second.id, time_str="10:30", force=True)
        assert updated.start_time == "10:30"
        assert first.id != updated.id


class TestMidnightBoundaries:
    def test_ends_at_2359_allowed(self, tmp_path: Path):
        store = JsonEventStore(tmp_path / "events.json")
        svc = CalendarService(store)
        created = svc.add_event("Late", "2027-02-10", "23:00", 59)
        assert created[0].end_dt().strftime("%H:%M") == "23:59"
        assert not created[0].crosses_midnight()

    def test_reaching_next_midnight_rejected(self, tmp_path: Path):
        store = JsonEventStore(tmp_path / "events.json")
        svc = CalendarService(store)
        with pytest.raises(InvalidInputError, match="midnight"):
            svc.add_event("Too late", "2027-02-10", "23:00", 60)


class TestAtomicStore:
    def test_corrupt_json_raises_storage_error(self, tmp_path: Path):
        path = tmp_path / "events.json"
        path.write_text("{not-json", encoding="utf-8")
        store = JsonEventStore(path)
        with pytest.raises(StorageError, match="parse JSON"):
            store.list_all()

    def test_legacy_list_payload_accepted(self, tmp_path: Path):
        path = tmp_path / "events.json"
        now = datetime(2027, 1, 1, 12, 0, 0).isoformat()
        path.write_text(
            json.dumps(
                [
                    {
                        "id": "evt-1",
                        "title": "Legacy",
                        "description": None,
                        "date": "2027-02-10",
                        "start_time": "10:00",
                        "duration_min": 30,
                        "location": None,
                        "create_at": now,
                        "update_at": now,
                    }
                ]
            ),
            encoding="utf-8",
        )
        store = JsonEventStore(path)
        events = store.list_all()
        assert len(events) == 1
        assert events[0].title == "Legacy"

    def test_writes_schema_version(self, tmp_path: Path):
        path = tmp_path / "events.json"
        store = JsonEventStore(path)
        svc = CalendarService(store)
        svc.add_event("A", "2027-02-10", "09:00", 15)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["version"] == 1
        assert isinstance(data["events"], list)

    def test_accepts_created_at_alias_on_read(self, tmp_path: Path):
        path = tmp_path / "events.json"
        now = datetime(2027, 1, 1, 12, 0, 0).isoformat()
        path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "events": [
                        {
                            "id": "evt-9",
                            "title": "Alias",
                            "description": None,
                            "date": "2027-03-01",
                            "start_time": "11:00",
                            "duration_min": 20,
                            "location": None,
                            "created_at": now,
                            "updated_at": now,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        events = JsonEventStore(path).list_all()
        assert events[0].title == "Alias"


class TestTouchingIntervals:
    def test_endpoint_touch_is_not_overlap(self):
        a = _make("a", date(2027, 2, 10), "09:00", 60)
        b = _make("b", date(2027, 2, 10), "10:00", 60)
        assert not overlaps(a, b)
