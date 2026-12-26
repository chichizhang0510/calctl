# calctl

A local command-line calendar manager for people who live in the terminal.

[![CI Status](https://github.com/chichizhang0510/calctl/workflows/Main%20Branch%20CI/badge.svg)](https://github.com/chichizhang0510/calctl/actions)
[![Coverage](https://codecov.io/gh/chichizhang0510/calctl/branch/main/graph/badge.svg)](https://codecov.io/gh/chichizhang0510/calctl)
[![Docker](https://img.shields.io/docker/v/chichizhang/calctl)](https://hub.docker.com/r/chichizhang/calctl)

`calctl` stores events in a single JSON file, detects scheduling conflicts, expands daily/weekly series, and speaks both human tables and machine JSON. Zero runtime dependencies. Python 3.10+.

For a full architectural critique and elevation notes, see [`ARCHITECTURE_AUDIT.md`](./ARCHITECTURE_AUDIT.md).

---

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install .
calctl --version
```

Editable / developer install:

```bash
pip install -e ".[dev]"
```

---

## Quick start

```bash
calctl add --title "Lunch with Alice" --date 2027-02-15 --time 12:00 --duration 60
calctl list
calctl agenda --week
calctl search "alice"
calctl show evt-........
calctl delete evt-........ --force
```

Conflict example:

```bash
calctl add --title "Dentist" --date 2027-02-15 --time 12:30 --duration 30
# Error: Event conflicts with existing events: ...
# Use --force to schedule anyway.

calctl add --title "Dentist" --date 2027-02-15 --time 12:30 --duration 30 --force
```

---

## Architecture

```
CLI (argparse)  →  CalendarService  →  EventStore (JSON)
       ↓                  ↓
  formatting.py     conflict / recurrence / timeutil
```

| Layer | Responsibility |
|---|---|
| `cli.py` | Parsing, confirmations, exit codes |
| `formatting.py` | Tables, agenda, public JSON |
| `service.py` | Validation, CRUD, conflict policy |
| `store.py` | Atomic JSON persistence + schema version |
| `models.py` | Immutable `Event` |
| `conflict.py` / `recurrence.py` / `timeutil.py` | Pure domain helpers |
| `config.py` | Paths, env overrides, limits |

**Design choices worth knowing:**

- Intervals are half-open `[start, end)` — back-to-back events do not conflict.
- Events must finish on the same local calendar day.
- Times are naive local clock values (no timezone DB).
- Recurring occurrences share a `series_id` and are capped at 366.
- Public JSON uses `created_at` / `updated_at`; the on-disk file keeps compatible field names and a `version` field.

---

## Commands

### Add

```bash
calctl add --title "Team Meeting" --date 2027-02-10 --time 14:00 --duration 60 \
  --description "Q1 Planning" --location "Room A"

calctl add --title "Standup" --date 2027-02-10 --time 09:00 --duration 15 \
  --repeat daily --count 5

calctl add --title "Weekly Review" --date 2027-02-10 --time 16:00 --duration 30 \
  --repeat weekly --count 4
```

### List / show / agenda / search

```bash
calctl list                 # upcoming (from today)
calctl list --today
calctl list --week           # Sunday–Saturday
calctl list --all            # include past events
calctl list --from 2027-02-01 --to 2027-02-28

calctl show evt-8a2f
calctl agenda               # today
calctl agenda --week
calctl agenda --date 2027-02-15
calctl search "meeting"
calctl search "standup" --title
```

### Edit / delete

```bash
calctl edit evt-8a2f --title "Updated" --duration 90
calctl edit evt-8a2f --time 10:30 --force          # allow overlap

calctl delete evt-8a2f --dry-run
calctl delete evt-8a2f --force
calctl delete --date 2027-02-15 --force
```

### Global flags

```bash
calctl --json list
calctl --no-color list
calctl --data-path ./tmp/events.json list
calctl --version
```

Environment overrides:

| Variable | Effect |
|---|---|
| `CALCTL_DATA_DIR` | Directory for the store (default `~/.calctl`) |
| `CALCTL_DATA_PATH` | Exact path to the JSON file |
| `NO_COLOR` | Disable ANSI color |
| `FORCE_COLOR` | Force ANSI color even when not a TTY |

---

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | General / storage error, or delete aborted |
| `2` | Invalid input |
| `3` | Not found |
| `4` | Scheduling conflict |
| `130` | Interrupted (`Ctrl+C`) |

---

## Data file

Default location: `~/.calctl/events.json`

```json
{
  "version": 1,
  "events": [
    {
      "id": "evt-8a2f1c0b",
      "title": "Lunch with Alice",
      "description": null,
      "date": "2027-02-15",
      "start_time": "12:00",
      "duration_min": 60,
      "location": null,
      "create_at": "2027-01-01T10:00:00",
      "update_at": "2027-01-01T10:00:00"
    }
  ]
}
```

Writes are atomic (`mkstemp` → `fsync` → `os.replace`). Legacy bare-list files still load and are upgraded on the next write.

---

## Docker

```bash
docker build -t calctl .
docker volume create calctl-data
docker run --rm -v calctl-data:/home/calctl/.calctl chichizhang/calctl list
```

---

## Development

```bash
pip install -e ".[dev]"
make test          # pytest + coverage (≥70%)
make lint          # ruff, mypy, bandit
make check-all     # lint + test + docs
make test-bats     # optional shell tests (requires bats)
```

CI (GitHub Actions):

- **PR Check** — lint, tests (≥70% coverage), docs
- **Main Branch CI** — lint, full tests (≥80% coverage), package build, docs deploy
- **Release** — SemVer tags build the Python package and push the Docker image

---

## License

MIT — see [`LICENSE`](./LICENSE).

## Author

ChiChi Zhang · [GitHub](https://github.com/chichizhang) · [Docker Hub](https://hub.docker.com/r/chichizhang/calctl)
