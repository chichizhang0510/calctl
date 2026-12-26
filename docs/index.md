# calctl

A local command-line calendar manager with conflict detection, recurring series, agenda views, and JSON output.

## Install

```bash
pip install .
calctl --help
```

## Highlights

- Add, edit, delete, search, and show events
- Half-open conflict detection with optional `--force`
- Daily / weekly recurrence (capped, with shared `series_id`)
- Day and week agenda views
- Atomic JSON persistence (`~/.calctl/events.json`)
- Stable exit codes for scripting

## Learn more

- [README](https://github.com/chichizhang0510/calctl#readme) — usage and design decisions
- [Architecture audit](https://github.com/chichizhang0510/calctl/blob/main/ARCHITECTURE_AUDIT.md) — critique and elevation notes
- [Docker Hub](https://hub.docker.com/r/chichizhang/calctl)
