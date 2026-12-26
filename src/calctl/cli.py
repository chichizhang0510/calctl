"""Command-line interface for calctl.

Responsibilities here are limited to argument parsing, output routing,
and mapping domain errors to process exit codes. Domain logic lives in
``CalendarService``; rendering lives in ``formatting``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from .color import Color
from .config import APP_NAME, APP_VERSION, default_data_path
from .errors import CalctlError
from .formatting import (
    event_to_dict,
    events_to_json,
    format_day_agenda,
    format_event_detail,
    format_event_table,
    format_search_table,
    format_week_agenda,
)
from .service import CalendarService
from .store import JsonEventStore

# Re-export for callers / tests that historically imported from this module.
__all__ = ["build_parser", "default_data_path", "main"]


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser and all subcommands."""
    examples = """Examples:
  calctl add --title "Meeting" --date 2026-03-15 --time 14:00 --duration 60
  calctl add --title "Standup" --date 2026-03-15 --time 10:00 --duration 30 \\
      --repeat weekly --count 4
  calctl list --today
  calctl agenda --week
  calctl search "meeting"
  calctl delete evt-8a2f --dry-run
  calctl --json list --from 2026-03-01 --to 2026-03-31
"""

    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description=(
            "calctl — a local command-line calendar manager.\n"
            "Create, list, search, and edit events with conflict detection,\n"
            "recurring series, agenda views, and JSON output for scripting."
        ),
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"{APP_NAME} {APP_VERSION}",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored output (also respects NO_COLOR)",
    )
    parser.add_argument(
        "--data-path",
        type=Path,
        default=None,
        help="Override path to the events JSON store",
    )

    fmt = parser.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    fmt.add_argument(
        "--plain",
        action="store_true",
        help="Emit plain text (default for human use)",
    )

    sub = parser.add_subparsers(dest="cmd", metavar="COMMAND")

    add = sub.add_parser("add", help="Add a new event (or recurring series)")
    add.add_argument("--title", required=True, help="Event title")
    add.add_argument("--date", required=True, help="Event date (YYYY-MM-DD)")
    add.add_argument("--time", required=True, help="Start time (HH:MM, 24-hour)")
    add.add_argument(
        "--duration",
        required=True,
        type=int,
        help="Duration in minutes (must finish the same day)",
    )
    add.add_argument("--description", help="Optional description")
    add.add_argument("--location", help="Optional location")
    add.add_argument(
        "--force",
        action="store_true",
        help="Skip conflict checks (including within a recurring series)",
    )
    add.add_argument(
        "--repeat",
        choices=["daily", "weekly"],
        help="Create a recurring series",
    )
    add.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of occurrences when --repeat is set (default: 1, max: 366)",
    )

    listp = sub.add_parser("list", help="List events (default: upcoming from today)")
    window = listp.add_mutually_exclusive_group()
    window.add_argument("--today", action="store_true", help="Only today's events")
    window.add_argument(
        "--week",
        action="store_true",
        help="Events in the current week (Sunday–Saturday)",
    )
    window.add_argument(
        "--all",
        dest="all_events",
        action="store_true",
        help="List every stored event, including past ones",
    )
    window.add_argument(
        "--from",
        dest="from_date",
        metavar="DATE",
        help="Range start (YYYY-MM-DD); use with optional --to",
    )
    listp.add_argument(
        "--to",
        dest="to_date",
        metavar="DATE",
        help="Range end (YYYY-MM-DD); requires --from",
    )

    show = sub.add_parser("show", help="Show event details and conflicts")
    show.add_argument("id", help="Event id (e.g. evt-8a2f)")

    deletep = sub.add_parser("delete", help="Delete event(s)")
    target = deletep.add_mutually_exclusive_group(required=True)
    target.add_argument("id", nargs="?", help="Event id to delete")
    target.add_argument(
        "--date",
        dest="date",
        help="Delete every event on this date (YYYY-MM-DD)",
    )
    deletep.add_argument(
        "--force",
        action="store_true",
        help="Skip interactive confirmation",
    )
    deletep.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without writing",
    )

    editp = sub.add_parser("edit", help="Edit an existing event")
    editp.add_argument("id", help="Event id (e.g. evt-8a2f)")
    editp.add_argument("--title", help="New title")
    editp.add_argument("--description", help="New description (empty clears)")
    editp.add_argument("--date", help="New date (YYYY-MM-DD)")
    editp.add_argument("--time", help="New start time (HH:MM)")
    editp.add_argument("--duration", type=int, help="New duration in minutes")
    editp.add_argument("--location", help="New location (empty clears)")
    editp.add_argument(
        "--force",
        action="store_true",
        help="Allow the edit even when it conflicts with another event",
    )

    searchp = sub.add_parser("search", help="Search events by keyword")
    searchp.add_argument("query", help="Case-insensitive partial match")
    searchp.add_argument(
        "--title",
        action="store_true",
        help="Search titles only",
    )

    agp = sub.add_parser("agenda", help="Agenda view for a day or week")
    mx = agp.add_mutually_exclusive_group()
    mx.add_argument(
        "--week",
        action="store_true",
        help="Show this week's agenda (Sunday–Saturday)",
    )
    mx.add_argument(
        "--date",
        help="Show agenda for a specific date (YYYY-MM-DD)",
    )

    return parser


def _confirm(prompt: str) -> bool:
    answer = input(prompt).strip().lower()
    return answer in {"y", "yes"}


def _resolve_store_path(args: argparse.Namespace) -> Path:
    if getattr(args, "data_path", None) is not None:
        return Path(args.data_path).expanduser()
    return default_data_path()


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entrypoint. Raises ``SystemExit`` with a stable exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    use_color = not args.no_color
    c_out = Color(use_color, stream="stdout")
    c_err = Color(use_color, stream="stderr")

    if args.cmd is None:
        parser.print_help()
        raise SystemExit(0)

    # --to without --from is invalid when not using today/week
    if args.cmd == "list" and args.to_date and not args.from_date and not (
        args.today or args.week
    ):
        print(
            c_err.red("Error: --to requires --from"),
            file=sys.stderr,
        )
        raise SystemExit(2)

    store = JsonEventStore(_resolve_store_path(args))
    svc = CalendarService(store)

    try:
        if args.cmd == "add":
            created = svc.add_event(
                args.title,
                args.date,
                args.time,
                args.duration,
                args.description,
                args.location,
                force=args.force,
                repeat=args.repeat,
                count=args.count,
            )
            if args.json:
                print(
                    json.dumps(
                        [event_to_dict(event) for event in created],
                        indent=2,
                        ensure_ascii=False,
                    )
                )
            elif len(created) == 1:
                print(c_out.green(f"Event {created[0].id} created successfully"))
            else:
                print(
                    c_out.green(
                        f"Recurring events created ({len(created)} occurrences):"
                    )
                )
                for event in created:
                    print(
                        f"- {event.id} {event.date.isoformat()} "
                        f"{event.start_time}-{event.end_dt().strftime('%H:%M')} "
                        f"{event.title}"
                    )

        elif args.cmd == "list":
            if args.today:
                events = svc.list_events(today_only=True)
            elif args.week:
                events = svc.list_events(week=True)
            elif getattr(args, "all_events", False):
                events = svc.list_events(all_events=True)
            elif args.from_date or args.to_date:
                from_d = svc.parse_date(args.from_date) if args.from_date else None
                to_d = svc.parse_date(args.to_date) if args.to_date else None
                events = svc.list_events(from_date=from_d, to_date=to_d)
            else:
                events = svc.list_events(from_date=date.today(), to_date=None)

            if args.json:
                print(events_to_json(events))
            elif not events:
                print(c_out.yellow("No events found."))
            else:
                print(format_event_table(events))

        elif args.cmd == "show":
            event, conflicts = svc.show_event_with_conflicts(args.id)
            if args.json:
                payload = {
                    "event": event_to_dict(event),
                    "conflicts": [event_to_dict(item) for item in conflicts],
                }
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                print(format_event_detail(event))
                if conflicts:
                    print(c_out.yellow("\nConflicts:"))
                    for item in conflicts:
                        print(
                            f'- {item.id} "{item.title}" '
                            f'({item.start_time}-{item.end_dt().strftime("%H:%M")})'
                        )
                else:
                    print(c_out.green("\nConflicts: none"))

        elif args.cmd == "search":
            results = svc.search_events(args.query, title_only=args.title)
            if args.json:
                print(
                    json.dumps(
                        [event_to_dict(event) for event in results],
                        indent=2,
                        ensure_ascii=False,
                    )
                )
            elif not results:
                print(c_out.yellow(f'Found 0 events matching "{args.query}"'))
            else:
                print(
                    c_out.yellow(
                        f'Found {len(results)} event(s) matching "{args.query}":'
                    )
                )
                print(format_search_table(results))

        elif args.cmd == "delete":
            _handle_delete(args, svc, c_out, c_err)

        elif args.cmd == "edit":
            event, changes = svc.edit_event(
                args.id,
                title=args.title,
                description=args.description,
                date_str=args.date,
                time_str=args.time,
                duration=args.duration,
                location=args.location,
                force=args.force,
            )
            if args.json:
                payload = {
                    "event": event_to_dict(event),
                    "changes": {
                        key: {"from": before, "to": after}
                        for key, (before, after) in changes.items()
                    },
                }
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                print(c_out.green(f"Updated: {event.id}"))
                if not changes:
                    print(c_out.yellow("No changes."))
                else:
                    print(c_out.bold("Changes:"))
                    for key, (before, after) in changes.items():
                        print(f"- {key}: {before} -> {after}")

        elif args.cmd == "agenda":
            if args.week:
                week = svc.agenda_week()
                if args.json:
                    payload = {
                        day.isoformat(): [event_to_dict(event) for event in day_events]
                        for day, day_events in week.items()
                    }
                    print(json.dumps(payload, indent=2, ensure_ascii=False))
                else:
                    print(format_week_agenda(week))
            else:
                day = svc.parse_date_public(args.date) if args.date else date.today()
                day_events = svc.agenda_day(day)
                if args.json:
                    print(events_to_json(day_events))
                else:
                    print(format_day_agenda(day, day_events))
        else:
            parser.print_help()
            raise SystemExit(0)

    except KeyboardInterrupt:
        print(c_err.red("\nCancelled."), file=sys.stderr)
        raise SystemExit(130) from None
    except CalctlError as exc:
        print(c_err.red(f"Error: {exc}"), file=sys.stderr)
        raise SystemExit(exc.exit_code) from None


def _handle_delete(
    args: argparse.Namespace,
    svc: CalendarService,
    c_out: Color,
    c_err: Color,
) -> None:
    if args.date:
        to_delete = svc.get_events_on_date(args.date)
        if not to_delete:
            if args.json:
                print(
                    json.dumps(
                        {"date": args.date, "deleted_count": 0, "deleted": []}
                    )
                )
            else:
                print(c_out.yellow("No events to delete."))
            raise SystemExit(0)

        if args.dry_run:
            if args.json:
                print(
                    json.dumps(
                        {
                            "action": "dry-run",
                            "date": args.date,
                            "targets": [event_to_dict(event) for event in to_delete],
                        },
                        indent=2,
                    )
                )
            else:
                print(
                    c_out.yellow(
                        f"Would delete {len(to_delete)} event(s) on {args.date}:"
                    )
                )
                for event in to_delete:
                    print(
                        f"- {event.id} {event.start_time}-"
                        f"{event.end_dt().strftime('%H:%M')} {event.title}"
                    )
            raise SystemExit(0)

        if not args.force and not args.json:
            print(
                c_out.yellow(
                    f"About to delete {len(to_delete)} event(s) on {args.date}:"
                )
            )
            for event in to_delete:
                print(
                    f"- {event.id} {event.start_time}-"
                    f"{event.end_dt().strftime('%H:%M')} {event.title}"
                )
            if not _confirm("Proceed? [y/N]: "):
                print(c_err.red("Aborted."), file=sys.stderr)
                raise SystemExit(1)

        deleted_events = to_delete
        deleted_count = svc.delete_on_date(args.date)
        if args.json:
            print(
                json.dumps(
                    {
                        "date": args.date,
                        "deleted_count": deleted_count,
                        "deleted": [event_to_dict(event) for event in deleted_events],
                    },
                    indent=2,
                )
            )
        else:
            print(c_out.green(f"Deleted {deleted_count} event(s)."))
        return

    event = svc.show_event(args.id)
    if args.dry_run:
        if args.json:
            print(
                json.dumps(
                    {"action": "dry-run", "targets": [event_to_dict(event)]},
                    indent=2,
                )
            )
        else:
            print(
                c_out.yellow(
                    f"Would delete: {event.id} {event.date.isoformat()} "
                    f"{event.start_time}-{event.end_dt().strftime('%H:%M')} "
                    f"{event.title}"
                )
            )
        raise SystemExit(0)

    if not args.force and not args.json:
        print(c_out.yellow("About to delete:"))
        print(
            f"  {event.id} {event.date.isoformat()} "
            f"{event.start_time}-{event.end_dt().strftime('%H:%M')} {event.title}"
        )
        if not _confirm("Proceed? [y/N]: "):
            print(c_err.red("Aborted."), file=sys.stderr)
            raise SystemExit(1)

    deleted_event = svc.delete_event(args.id)
    if args.json:
        print(
            json.dumps({"deleted": [event_to_dict(deleted_event)]}, indent=2)
        )
    else:
        print(c_out.green(f"Deleted: {deleted_event.id}"))
