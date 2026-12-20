# recur

**Discipline: Precision.** A recurrence-rule engine for RFC 5545 (`RRULE`), built
to be right rather than clever: a strict parser with caret-pointed errors, an
expander that survives hostile input, and 140 tests that try to break it.

An `RRULE` is write-only text. `FREQ=MONTHLY;INTERVAL=2;BYDAY=1SU,-1SU;BYSETPOS=-1`
is either "the last Sunday of every second month" or a bug waiting in a calendar
product, and there is no way to tell which by looking. `recur` parses it,
expands it, and explains it in English. Calendar servers, cron-to-iCal bridges
and "next 5 occurrences" previews all need the same three things, and the
mistakes they make are the ones this project is tested against: leap days,
month ends, negative ordinals, week numbering, and daylight-saving gaps.

## Run it

No dependencies. Python 3.9 or newer (it uses `zoneinfo` from the standard
library).

```console
$ python3 -m recur expand --rrule 'FREQ=MONTHLY;BYDAY=-1FR' --dtstart 20260101T0900 --count 3
2026-01-30T09:00:00
2026-02-27T09:00:00
2026-03-27T09:00:00
```

```console
$ python3 -m recur explain --rrule 'FREQ=YEARLY;BYMONTH=11;BYDAY=TU;BYMONTHDAY=2,3,4,5,6,7,8' --dtstart 20261103T0900
Rule:  RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=TU;BYMONTHDAY=2,3,4,5,6,7,8
Start: 2026-11-03 09:00:00 (no time zone)

Reads as: Every year in November, on the 2nd, 3rd, 4th, 5th, 6th, 7th and 8th,
on Tuesday, at 09:00:00, starting 2026-11-03 09:00:00, forever.

Parts:
  FREQ=YEARLY                repeat every year (before INTERVAL is applied)
  BYMONTH=11                 only in November
  BYDAY=TU                   only on Tuesday
  BYMONTHDAY=2,3,4,5,6,7,8   only on the 2nd, 3rd, 4th, 5th, 6th, 7th and 8th

First period (year 2026) generates 1 occurrence: 2026-11-03 09:00:00
```

A bad rule is a message you can act on, not a stack trace:

```console
$ python3 -m recur expand --rrule 'FREQ=WEEKLY;BYMONTHDAY=1' --dtstart 20260101
error: BYMONTHDAY cannot be used with FREQ=WEEKLY
  FREQ=WEEKLY;BYMONTHDAY=1
              ^^^^^^^^^^
hint: a weekly rule selects days with BYDAY
$ echo $?
2
```

### Subcommands

| Command | What it does |
| --- | --- |
| `expand` | list occurrences (`--count`, `--until`, `--limit`, `--format iso\|table`, `--json`) |
| `next` | the next few occurrences from a moment (`--from`, `-n`) |
| `validate` | parse a rule, name the problem, and report whether it can ever match |
| `explain` | one sentence, one line per part, and the first period's candidates |

Common flags: `--dtstart` (iCalendar or ISO 8601), `--tz` (IANA name),
`--exdate` (repeatable, iCalendar or ISO 8601, `Z` allowed).

Exit codes: `0` success, `2` invalid rule or start value, `3` valid rule that
would cost more work than the limits allow.

## Run the tests

One command, from the repository root, on a clean checkout:

```console
$ python3 -m unittest discover -s tests -t .
```

140 tests, about 4 seconds, no network, no packages.

## What the tests actually check

| Area | What is covered |
| --- | --- |
| RFC 5545 §3.8.5.3 | 33 of the RFC's own worked examples, with the expected values copied from the RFC text, including the daylight-saving switch inside them |
| Week numbering | `BYWEEKNO` and `WKST` checked against `date.isocalendar()` for **every** week number from 1990 to 2040 (5,322 cases), positive and negative |
| Leap years and month ends | 29 February yearly and monthly, day 366, day 31 in short months, `BYMONTHDAY=-1` in February |
| Ordinals | `1MO`, `-1FR`, `-2MO`, `5MO` (months that have no fifth Monday), intersections with `BYMONTHDAY` |
| `BYSETPOS` | last workday of the month, first and last candidate, positions that do not exist |
| Time zones | wall clock expansion across DST, the spring gap, the autumn fold, `UNTIL` in UTC, `EXDATE` in UTC |
| Hostile input | 38 malformed rules each with the message they must produce, 3,000 random strings, 1,500 mutations of a valid rule, 2,000 random start values: nothing but `RecurError` may escape |
| Cost limits | a rule that would generate 32 million candidates in one period is refused in milliseconds instead of hanging |

A development harness also compares the engine against `python-dateutil` over a
random corpus:

```console
$ python3 tools/differential.py --rules 300 --seed 11
checked 237 rules, 63 skipped, 0 disagreements
```

(That harness needs `python-dateutil`; the test suite does not. Across five
seeds it checked 1,178 rules with no disagreement. The skipped rules are the
ones where dateutil and the RFC disagree, listed below.)

## Decisions the README has to state

These are the places where a recurrence engine has to choose. Each one is a
test, not a paragraph.

1. **Expansion happens on the wall clock, then a zone is attached.** A daily
   09:00 rule stays at 09:00 local across a DST change, which is what the RFC
   requires and what users expect.
2. **A local time that does not exist moves forward by the gap.** 02:30 on a
   spring-forward day becomes 03:30 with the new offset.
3. **A local time that happens twice takes the first occurrence** (the earlier
   offset, `fold=0`).
4. **`BYSETPOS` counts positions inside the whole period, before `DTSTART`.**
   So `BYDAY=TH;BYSETPOS=1` starting mid-month produces nothing in that first
   month, because the first Thursday is before the start. This is the RFC's
   reading; `python-dateutil` does the opposite for `FREQ=WEEKLY` only.
5. **`BYWEEKNO` uses ISO 8601 week numbering**, verified against
   `date.isocalendar()`. `python-dateutil` does not match ISO here, and it
   mis-applies `BYSETPOS` to `BYWEEKNO` rules, so those rules are skipped in the
   differential harness rather than copied.
6. **`BYWEEKNO` without `BYDAY` yields every day of that week**, which is the
   common reading (and dateutil's); the RFC does not say.
7. **A `BYDAY` that mixes a numbered weekday with a plain one is accepted**
   (`BYDAY=2TU,FR` means the second Tuesday and every Friday). The RFC's
   grammar allows it; `python-dateutil` returns nothing at all for those rules.
8. **`COUNT` limits the occurrences the rule generates, before `EXDATE`
   removes any.** Removing one instance of a `COUNT=3` rule leaves two.
9. **`BYMONTH` acts as a filter for every frequency**, not only `FREQ=YEARLY`
   as the RFC's applicability table says. `FREQ=MONTHLY;BYMONTH=2` means
   February only.
10. **`UNTIL` is inclusive** and is compared as an instant when it ends in `Z`.
11. **Cost is bounded.** A rule that generates more than 200,000 candidates in
    one period is refused (`--max-candidates`), and a rule that matches nothing
    is detected after a per-frequency budget of empty periods instead of looping
    forever. Both are `RecurLimitError`, exit code `3`.

## What it does not do

Named so the claim list stays honest:

- No `RDATE` and no `VCALENDAR`/`VEVENT` parsing. It reads a rule and a start,
  not a whole calendar file.
- Leap seconds: `BYSECOND=60` is accepted but yields `:59`, because Python's
  `datetime` cannot represent a leap second.
- `BYSECOND`/`BYMINUTE`/`BYHOUR` for `FREQ=SECONDLY` act as filters (the
  RFC's model), so an impossible combination such as `FREQ=SECONDLY;INTERVAL=5;
  BYSECOND=2` from a start on second 0 is reported as "cannot match" rather
  than silently producing nothing.
- No time zone database of its own: it uses the system `zoneinfo`, so a system
  without tzdata cannot expand zoned rules. `--tz` is optional for that reason.

## How AI tools were used

The code was written in this 72-hour window with an AI assistant pair
programming: the assistant wrote the first draft of each module and the tests,
and the human directed the design, chose the lane, and reviewed the result.
Every part is explained in `docs/DESIGN.md`, in enough detail to defend it.

The assistant is also how the differential harness against `python-dateutil`
was run. It found four real bugs during the build (a `BYWEEKNO` week that
starts in the previous year, `BYMONTH` ignored for `FREQ=MONTHLY`, an overflow
past year 9999, and a fast-forward that skipped an occurrence), which is
evidence for the tests rather than a claim about them.

## Layout

```
recur/errors.py     RecurError with a caret position; RecurLimitError
recur/parser.py     strict parser: parts, ranges, RFC structural rules
recur/expand.py     period-based expansion, week numbering, DST, limits
recur/explain.py    the English sentence, the part-by-part notes
recur/cli.py        argparse front end and exit codes
tests/              140 tests: RFC examples, edges, zones, hostile, CLI
tools/differential.py   optional comparison against python-dateutil
docs/DESIGN.md      how it works and why, in enough detail to explain it
docs/index.html     the one-page demo linked from the submission
```

Licence: none required by the competition; the code is the author's.
