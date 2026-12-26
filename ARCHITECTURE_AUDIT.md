# calctl — Project Overview & Architecture Audit

**Project:** `calctl` (local command-line calendar manager)  
**Audit scope:** full repository (`src/`, `tests/`, CI, packaging, Docker)  
**Elevated release:** `0.2.0`

---

## 1. What calctl is

`calctl` is a zero-dependency Python CLI for managing personal calendar events on a single machine. Events live in a local JSON file (`~/.calctl/events.json` by default). The tool supports:

| Capability | Status |
|---|---|
| Add / edit / delete / show / search | Yes |
| List (today, week, range, all, upcoming) | Yes |
| Day and week agenda views | Yes |
| Conflict detection (`[start, end)` half-open) | Yes |
| `--force` on add **and** edit | Yes |
| Daily / weekly recurring series | Yes (with shared `series_id`) |
| Human tables + `--json` for scripting | Yes |
| Stable exit codes (0 / 1 / 2 / 3 / 4 / 130) | Yes |
| Atomic JSON persistence + schema version | Yes |
| Docker image + GitHub Actions CI | Yes |
| Timezones / multi-day events / invitations | Out of scope (local naive datetimes) |

It began as coursework scaffolding: a thin CLI over a JSON file with conflict checks. The codebase already had solid bones (typed errors, frozen `Event`, layered service/store, broad tests, CI). This elevation turns that into a clean, portfolio-ready tool with hardened edges and honest documentation.

---

## 2. Pre-elevation structure (what we found)

```
src/calctl/
  cli.py          # argparse + formatting + dispatch (god module ~420 lines)
  service.py      # business logic + date/time helpers mixed in
  store.py        # JSON I/O with a fragile atomic-write finally block
  models.py       # Event dataclass
  conflict.py     # overlaps()
  errors.py       # exit-code hierarchy
  color.py        # ANSI helper
  config.py       # empty stub (one Chinese comment)
  __main__.py / __init__.py
```

Concerns were *almost* separated, but presentation lived inside the CLI, recurrence was inline in `add_event`, config was unused, and the Docker/`CALCTL_DATA_DIR` story did not match the code.

---

## 3. Issues found (honest critique)

### Critical

1. **Atomic write finally-block risk** (`store._save_data`)  
   After a successful `Path.replace`, a `finally` attempted to unlink the temp path and could raise `StorageError`, turning a successful save into a failure (or masking the original error). Fixed with `os.replace` + unlink-only-on-failure + `fsync`.

2. **Recurring series did not check internal self-overlap**  
   A generated batch was only checked against *existing* store events, not against sibling occurrences in the same batch.

3. **`edit` had no `--force`**  
   Add could override conflicts; edit could not. UX inconsistency and a real scripting gap.

### High

4. **Empty / unused `config.py`** while Docker set `CALCTL_DATA_DIR` that the app never read.  
5. **CLI owned all formatting** — table/agenda/JSON logic could not be reused or unit-tested cleanly.  
6. **JSON field naming split**: on-disk `create_at` / `update_at` vs CLI JSON `created_at` / `updated_at`.  
7. **`list --from` / `--to` not mutually exclusive with `--today` / `--week`** — contradictory flag combos were accepted.  
8. **No store schema version** — forward migrations would be guesswork.  
9. **Dockerfile dockerignore file was named `. dockerignore` (leading space)** — Docker never applied it.  
10. **Tests hardcoded February 2026 dates** — by late 2026, default “upcoming” list filters made many integration/e2e cases fail silently against wall-clock time.

### Medium

11. No recurrence series identity (occurrences were unrelated rows).  
12. No `--all` list mode; README claimed “list all” while code listed from today.  
13. Duration upper bound allowed values that still crossed midnight depending on start time (caught only later).  
14. ID helper comment said “4 hex chars” but `token_hex(4)` yields 8.  
15. Dead comment in service: “edit event still needs to be implemented”.  
16. Mixed Chinese/English comments; placeholder Docker/`Makefile` usernames.  
17. Bats suite not run in CI; coverage thresholds differed between PR (70%) and main (80%).

### Low

18. Naive local datetimes only (acceptable for a personal CLI; must be documented).  
19. No file locking → last-writer-wins under concurrent processes.  
20. `main()` used a mix of `sys.exit` and `raise SystemExit`.  
21. Docs site (`docs/index.md`) was a stub pointing at the README.

---

## 4. Elevated architecture

```
src/calctl/
  cli.py           # argparse + command dispatch only
  formatting.py    # tables, agenda, public JSON serializers
  service.py       # CalendarService over EventStore protocol
  store.py         # EventStore protocol + JsonEventStore (atomic)
  models.py        # Event (+ optional series_id)
  conflict.py      # overlaps / find_conflicts / find_pair_conflicts
  recurrence.py    # daily/weekly expansion + count caps
  timeutil.py      # date/time/duration/week-bound helpers
  config.py        # paths, env overrides, limits, version
  color.py         # TTY-aware ANSI (+ NO_COLOR / FORCE_COLOR)
  errors.py        # typed errors + stable exit codes
```

### Design decisions

- **Half-open intervals** `[start, end)` — adjacent events that touch endpoints do not conflict.
- **Same-day only** — events that would end on the next calendar day are rejected; keeps the date-keyed model honest.
- **Naive local time** — no timezone database dependency; suitable for a personal laptop calendar.
- **Atomic replace writes** — temp file in the same directory + `os.replace` + best-effort directory `fsync`.
- **Schema `version: 1`** — legacy bare lists and unversioned dicts still load; next write upgrades them.
- **Public JSON uses `created_at` / `updated_at`**; on-disk retains `create_at` / `update_at` for compatibility and accepts either on read.
- **Env overrides:** `CALCTL_DATA_DIR`, `CALCTL_DATA_PATH`, plus CLI `--data-path`.
- **Recurrence cap** at 366 occurrences to avoid accidental DoS via `--count`.

---

## 5. How it was elevated (change summary)

| Area | Change |
|---|---|
| Layering | Split CLI / formatting / timeutil / recurrence / store protocol |
| Persistence | Fixed atomic save; schema version; legacy payload support; fsync |
| Conflicts | Internal series checks; `edit --force`; shared helpers |
| Recurrence | Dedicated module; `series_id`; max count |
| CLI UX | Clearer help; `--all`; `--data-path`; `--force` on edit; mutual exclusion for list windows |
| Config | Real defaults + env; version `0.2.0` |
| Packaging | Fixed `.dockerignore`; Dockerfile/Makefile metadata |
| Tests | Date fixtures moved off the past; new edge-case / timeutil / recurrence / formatting suites; e2e falls back to `python -m calctl` |
| Docs | This audit + rewritten README + docs index |

---

## 6. Test results (post-elevation)

```
pytest tests/ -q
320 passed, 1 deselected
```

Coverage target remains ≥70% on PR / ≥80% on main via existing GitHub Actions workflows. New unit modules cover midnight boundaries, atomic/legacy store payloads, recurrence caps, edit `--force`, and public JSON field names.

---

## 7. Remaining intentional limitations

These are documented product boundaries, not unfinished homework:

- No IANA timezone conversion or DST-aware recurrence.
- No multi-day or all-day event type (all-day can be approximated as `00:00` + 1439 minutes).
- No cross-process file lock (single-user CLI assumption).
- No cloud sync, reminders, or invitees.
- Bats shell tests remain optional (`make test-bats`) and are not required in CI.

---

## 8. Suggested next increments (optional)

1. Advisory `fcntl` lock around store mutations.  
2. `rrule`-style monthly recurrence once a real user asks for it.  
3. Freeze wall-clock in CI with a small `freezegun` fixture for any remaining `date.today()` assertions.  
4. Publish to PyPI under the existing release workflow.
