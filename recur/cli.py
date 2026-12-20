"""Command line interface for ``recur``.

Four subcommands:

    expand     list occurrences
    next       the next few occurrences from a given moment
    validate   check a rule and say what is wrong, with a caret
    explain    say what the rule means in plain English

Exit codes are part of the interface, because a tool that is meant to be
scripted should say *how* it failed:

    0  success
    2  the rule or start value is invalid
    3  the rule is valid but too expensive to expand with the limits given
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import RecurError, RecurLimitError
from .expand import DEFAULT_MAX_CANDIDATES, occurrences
from .explain import explain, leap_note
from .parser import parse_dtstart, parse_rule

EXIT_OK = 0
EXIT_INVALID = 2
EXIT_LIMIT = 3


def build_parser():
    parser = argparse.ArgumentParser(
        prog="recur",
        description="Expand, validate and explain RFC 5545 recurrence rules.",
        epilog="Examples:\n"
        "  recur expand --rrule 'FREQ=MONTHLY;BYDAY=-1FR' --dtstart 20260101T0900 --count 3\n"
        "  recur next --rrule 'FREQ=WEEKLY;BYDAY=TU,TH' --dtstart 20260101T0900 --from 2026-06-01T00:00 -n 2\n"
        "  recur validate --rrule 'FREQ=WEEKLY;BYMONTHDAY=1'\n"
        "  recur explain --rrule 'FREQ=YEARLY;BYMONTH=11;BYDAY=4TH' --dtstart 20261126T0000\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def common(sub):
        sub.add_argument("--rrule", required=True, help="the rule, with or without the RRULE: prefix")
        sub.add_argument("--dtstart", required=True, help="start, e.g. 20260101T090000 or 2026-01-01T09:00")
        sub.add_argument("--tz", help="IANA time zone for the start and the output, e.g. Asia/Kolkata")
        sub.add_argument("--exdate", action="append", default=[], metavar="VALUE",
                         help="exclude this date-time; repeatable")

    expand = subparsers.add_parser("expand", help="list occurrences")
    common(expand)
    expand.add_argument("--count", type=int, help="how many occurrences to list (overrides the rule's COUNT)")
    expand.add_argument("--until", help="stop at this date-time, inclusive")
    expand.add_argument("--limit", type=int, default=100, help="hard cap on lines printed (default 100)")
    expand.add_argument("--max-candidates", type=int, default=DEFAULT_MAX_CANDIDATES,
                        help=argparse.SUPPRESS)
    expand.add_argument("--json", action="store_true", help="print a JSON array")
    expand.add_argument("--format", choices=("iso", "table"), default="iso")

    nxt = subparsers.add_parser("next", help="the next occurrences from a moment")
    common(nxt)
    nxt.add_argument("--from", dest="from_when", required=True, help="only occurrences at or after this")
    nxt.add_argument("-n", "--number", type=int, default=3, help="how many to show (default 3)")
    nxt.add_argument("--json", action="store_true", help="print a JSON array")

    validate = subparsers.add_parser("validate", help="check a rule")
    validate.add_argument("--rrule", required=True)
    validate.add_argument("--dtstart", help="also check the rule against this start")
    validate.add_argument("--tz")
    validate.add_argument("--json", action="store_true")

    expl = subparsers.add_parser("explain", help="say what a rule means")
    common(expl)
    expl.add_argument("--json", action="store_true")

    return parser


def _zone(name):
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise RecurError(
            "unknown time zone %r" % name,
            hint="use an IANA name such as Asia/Kolkata or Europe/London",
        ) from None


def _format(value, style):
    if style == "table":
        weekday = value.strftime("%a")
        return "%s  %s" % (value.isoformat(), weekday)
    return value.isoformat()


def _print_values(values, as_json, style="iso"):
    if as_json:
        print(json.dumps([value.isoformat() for value in values], indent=2))
        return
    for value in values:
        print(_format(value, style))


def _dtstart_and_rule(args):
    rule = parse_rule(args.rrule)
    dtstart, _is_utc, _is_date = parse_dtstart(args.dtstart)
    tz = _zone(getattr(args, "tz", None))
    return rule, dtstart, tz


def command_expand(args):
    rule, dtstart, tz = _dtstart_and_rule(args)
    limit = args.limit if args.limit is not None else 100
    if limit < 1:
        raise RecurError("--limit must be at least 1")
    kwargs = {}
    if args.max_candidates:
        kwargs["max_candidates"] = args.max_candidates
    if args.until:
        # --until on the command line is a hard stop, applied after expansion.
        stop, _utc, _date = parse_dtstart(args.until)
    else:
        stop = None

    values = []
    for value in occurrences(
        rule, dtstart, tz=tz, exdates=args.exdate, limit=limit, **kwargs
    ):
        if stop is not None:
            comparable = value.replace(tzinfo=None) if tz is None else value
            if comparable > stop:
                break
        values.append(value)
    if args.count is not None:
        values = values[: args.count]
    _print_values(values, args.json, args.format)
    return EXIT_OK


def command_next(args):
    rule, dtstart, tz = _dtstart_and_rule(args)
    if args.number < 1:
        raise RecurError("-n must be at least 1")
    start, _utc, _date = parse_dtstart(args.from_when)
    if tz is not None and start.tzinfo is None:
        start = start.replace(tzinfo=tz)
    values = []
    for value in occurrences(
        rule, dtstart, tz=tz, exdates=args.exdate, start_from=start, limit=args.number
    ):
        values.append(value)
    _print_values(values, args.json)
    return EXIT_OK


def command_validate(args):
    rule = parse_rule(args.rrule)
    notes = []
    status = "ok"
    if args.dtstart:
        dtstart, _utc, _date = parse_dtstart(args.dtstart)
        tz = _zone(args.tz)
        note = leap_note(rule, dtstart)
        if note:
            notes.append(note)
        try:
            found = None
            for value in occurrences(rule, dtstart, tz=tz, limit=1):
                found = value
                break
        except RecurLimitError as exc:
            status = "cannot match"
            notes.append(exc.message)
            found = None
        if found is None and status == "ok":
            status = "cannot match"
            notes.append("no occurrence found; check the BY parts against the start")
        elif found is not None:
            notes.append("first occurrence: " + found.isoformat())
    if args.json:
        print(json.dumps({"status": status, "rule": rule.to_line(), "notes": notes}, indent=2))
    else:
        print("ok: " + rule.to_line())
        for note in notes:
            print("note: " + note)
    return EXIT_OK


def command_explain(args):
    rule, dtstart, tz = _dtstart_and_rule(args)
    text = explain(rule, dtstart, tz=args.tz)
    if args.json:
        print(
            json.dumps(
                {
                    "rule": rule.to_line(),
                    "dtstart": dtstart.isoformat(),
                    "timezone": args.tz,
                    "text": text,
                },
                indent=2,
            )
        )
    else:
        print(text)
    return EXIT_OK


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "expand": command_expand,
        "next": command_next,
        "validate": command_validate,
        "explain": command_explain,
    }
    try:
        return handlers[args.command](args)
    except RecurLimitError as exc:
        print(exc.render(), file=sys.stderr)
        return EXIT_LIMIT
    except RecurError as exc:
        print(exc.render(), file=sys.stderr)
        return EXIT_INVALID
    except BrokenPipeError:  # pragma: no cover - happens when piped to head
        return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
