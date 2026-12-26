"""Event persistence: protocol and atomic JSON file store."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .config import STORE_SCHEMA_VERSION
from .errors import InvalidInputError, StorageError
from .models import Event


@runtime_checkable
class EventStore(Protocol):
    """Persistence interface used by CalendarService."""

    def list_all(self) -> list[Event]: ...

    def get_by_id(self, event_id: str) -> Event | None: ...

    def add(self, event: Event) -> None: ...

    def add_many(self, events: list[Event]) -> None: ...

    def update(self, event: Event) -> None: ...

    def delete_by_id(self, event_id: str) -> bool: ...

    def delete_by_date(self, date_str: str) -> int: ...


class JsonEventStore:
    """JSON file store with atomic replace writes and schema versioning.

    On-disk shape::

        {
          "version": 1,
          "events": [ ... ]
        }

    Legacy payloads that are a bare list, or a dict without ``version``,
    are accepted on read and rewritten in the current schema on the next
    successful write.
    """

    def __init__(self, path: Path):
        self.path = Path(path)

    def list_all(self) -> list[Event]:
        data = self._load_data()
        events = [self._event_from_dict(item) for item in data["events"]]
        events.sort(key=lambda e: (e.date.isoformat(), e.start_time, e.id))
        return events

    def get_by_id(self, event_id: str) -> Event | None:
        for item in self._load_data()["events"]:
            if item.get("id") == event_id:
                return self._event_from_dict(item)
        return None

    def add(self, event: Event) -> None:
        data = self._load_data()
        if any(item.get("id") == event.id for item in data["events"]):
            raise StorageError(f"Event with id {event.id} already exists") from None
        data["events"].append(self._event_to_dict(event))
        self._save_data(data)

    def add_many(self, events: list[Event]) -> None:
        data = self._load_data()
        existing_ids = {item.get("id") for item in data["events"]}

        for event in events:
            if event.id in existing_ids:
                raise StorageError(f'Duplicate event id "{event.id}"') from None
            data["events"].append(self._event_to_dict(event))
            existing_ids.add(event.id)

        self._save_data(data)

    def update(self, event: Event) -> None:
        data = self._load_data()
        for index, item in enumerate(data["events"]):
            if item.get("id") == event.id:
                data["events"][index] = self._event_to_dict(event)
                self._save_data(data)
                return
        raise StorageError(f"Event with id {event.id} not found") from None

    def delete_by_id(self, event_id: str) -> bool:
        data = self._load_data()
        for index, item in enumerate(data["events"]):
            if item.get("id") == event_id:
                del data["events"][index]
                self._save_data(data)
                return True
        return False

    def delete_by_date(self, date_str: str) -> int:
        try:
            target = date.fromisoformat(date_str.strip())
        except ValueError:
            raise InvalidInputError(f"Invalid date format: {date_str}") from None

        data = self._load_data()
        before = len(data["events"])
        data["events"] = [
            item for item in data["events"] if item.get("date") != target.isoformat()
        ]
        deleted = before - len(data["events"])
        if deleted > 0:
            self._save_data(data)
        return deleted

    # ---------- internals ----------

    def _ensure_parent(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"Failed to ensure file exists: {exc}") from None

    def _empty_payload(self) -> dict[str, Any]:
        return {"version": STORE_SCHEMA_VERSION, "events": []}

    def _load_data(self) -> dict[str, Any]:
        self._ensure_parent()
        if not self.path.exists():
            return self._empty_payload()

        try:
            raw = self.path.read_text(encoding="utf-8")
            if not raw.strip():
                return self._empty_payload()

            loaded = json.loads(raw)
            if isinstance(loaded, list):
                return {"version": STORE_SCHEMA_VERSION, "events": loaded}
            if isinstance(loaded, dict) and "events" in loaded:
                if not isinstance(loaded["events"], list):
                    raise StorageError("Invalid data format: events must be a list")
                loaded.setdefault("version", STORE_SCHEMA_VERSION)
                return loaded
            raise StorageError(f"Invalid data format: {loaded}") from None
        except json.JSONDecodeError as exc:
            raise StorageError(f"Failed to parse JSON: {exc}") from None
        except OSError as exc:
            raise StorageError(f"Failed to read file: {exc}") from None

    def _save_data(self, data: dict[str, Any]) -> None:
        """Atomically write *data* via temp file + ``os.replace``.

        Temporary files are removed only on failure. A successful replace
        already moves the temp path into place, so a post-success unlink
        must never run (it can race or mask success on some platforms).
        """
        self._ensure_parent()
        payload = {
            "version": int(data.get("version", STORE_SCHEMA_VERSION)),
            "events": data["events"],
        }
        content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

        tmp_path: str | None = None
        try:
            fd, tmp_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            try:
                os.write(fd, content.encode("utf-8"))
                os.fsync(fd)
            finally:
                os.close(fd)

            os.replace(tmp_path, self.path)
            tmp_path = None  # ownership transferred; do not unlink
            self._fsync_directory()
        except OSError as exc:
            raise StorageError(f"Failed to write file: {exc}") from None
        finally:
            if tmp_path is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

    def _fsync_directory(self) -> None:
        """Best-effort directory fsync so the rename itself is durable."""
        try:
            dir_fd = os.open(str(self.path.parent), os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(dir_fd)
        except OSError:
            pass
        finally:
            os.close(dir_fd)

    def _event_to_dict(self, event: Event) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": event.id,
            "title": event.title,
            "description": event.description,
            "date": event.date.isoformat(),
            "start_time": event.start_time,
            "duration_min": event.duration_min,
            "location": event.location,
            "create_at": event.create_at.isoformat(),
            "update_at": event.update_at.isoformat(),
        }
        if event.series_id is not None:
            payload["series_id"] = event.series_id
        return payload

    def _event_from_dict(self, data: dict[str, Any]) -> Event:
        try:
            create_raw = data.get("create_at", data.get("created_at"))
            update_raw = data.get("update_at", data.get("updated_at"))
            if create_raw is None or update_raw is None:
                raise KeyError("create_at/update_at")

            return Event(
                id=str(data["id"]),
                title=str(data["title"]),
                description=data.get("description"),
                date=date.fromisoformat(str(data["date"])),
                start_time=str(data["start_time"]),
                duration_min=int(data["duration_min"]),
                location=data.get("location"),
                create_at=datetime.fromisoformat(str(create_raw)),
                update_at=datetime.fromisoformat(str(update_raw)),
                series_id=(
                    str(data["series_id"]) if data.get("series_id") is not None else None
                ),
            )
        except KeyError as exc:
            raise StorageError(f"Missing required field: {exc}") from None
        except (TypeError, ValueError) as exc:
            raise StorageError(f"Invalid event record: {exc}") from None

    # Back-compat name used by older unit tests
    def _ensure_file(self) -> None:
        self._ensure_parent()
        if not self.path.exists():
            self._save_data(self._empty_payload())
