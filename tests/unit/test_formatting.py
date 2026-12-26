"""Unit tests for output formatters."""

from __future__ import annotations

import json
from datetime import date, datetime

from calctl.formatting import event_to_dict, events_to_json, format_event_table
from calctl.models import Event


def _event(**kwargs) -> Event:
    now = datetime(2027, 1, 1, 12, 0, 0)
    base = dict(
        id="evt-abcd",
        title="Demo",
        description=None,
        date=date(2027, 2, 10),
        start_time="10:00",
        duration_min=60,
        location=None,
        create_at=now,
        update_at=now,
    )
    base.update(kwargs)
    return Event(**base)


class TestEventToDict:
    def test_public_json_uses_created_updated_names(self):
        payload = event_to_dict(_event())
        assert "created_at" in payload
        assert "updated_at" in payload
        assert "create_at" not in payload
        assert payload["id"] == "evt-abcd"

    def test_series_id_included_when_present(self):
        payload = event_to_dict(_event(series_id="ser-1"))
        assert payload["series_id"] == "ser-1"

    def test_events_to_json_roundtrip_shape(self):
        raw = events_to_json([_event()])
        loaded = json.loads(raw)
        assert loaded[0]["title"] == "Demo"


class TestTables:
    def test_table_contains_headers_and_row(self):
        text = format_event_table([_event()])
        assert "ID" in text
        assert "evt-abcd" in text
        assert "60 min" in text
