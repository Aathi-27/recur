# How `recur` works, in enough detail to explain it

This file exists because the competition rules say someone on the team must be
able to explain every part of the code. It is written to be read in ten
minutes, in order, and it names the trade-off behind each decision.

## The shape of the problem

An `RRULE` says "repeat this, with these limits". The RFC defines it as a
*period* rule: choose a frequency (year, month, week, day, hour, minute,
second), then for each period list the date-times inside it that satisfy every
`BY*` part. `INTERVAL` skips periods. `COUNT`/`UNTIL` stop the sequence. That
definition is the algorithm, and `expand.py` implements it literally, which is
why the RFC's own worked examples pass without special cases.

Three properties fall out of doing it that way:

- **No brute force.** A yearly rule costs one period per year, so asking for
  the 500th occurrence of `FREQ=YEARLY` is 500 cheap iterations, not a scan of
  every second between now and then.
- **Filters compose.** `BYMONTH`, `BYMONTHDAY`, `BYDAY`, `BYYEARDAY` and
  `BYWEEKNO` all narrow the same period's candidate list, so combinations are
  intersections by construction rather than by special case.
- **Order is natural.** Candidates are built sorted inside the period, and
  periods advance monotonically, so the output is already in order.

## The five modules

`errors.py`
: `RecurError` carries a message, the source text, a position and a length, so
  the CLI can print a caret under the exact characters that are wrong.
  `RecurLimitError` is a subclass: "this is valid but too expensive" is a
  different answer from "this is invalid", and the exit codes differ (`3` vs
  `2`) so a script can tell them apart.

`parser.py`
: Splits the rule into parts, keeping each part's offset. Turns values into
  typed fields. Enforces the RFC's *structural* rules, which are the ones about
  which parts may appear together: `BYWEEKNO` only with `FREQ=YEARLY`,
  `BYMONTHDAY` never with `FREQ=WEEKLY`, a numbered `BYDAY` only with
  `MONTHLY`/`YEARLY` and never with `BYWEEKNO`, `BYSETPOS` needs something to
  select from, `COUNT` and `UNTIL` are mutually exclusive, and every value is
  range-checked with zero rejected where it is meaningless. The parser does not
  decide meaning; it decides legality.

`expand.py`
: The engine. `occurrences()` is a generator: it walks periods, builds the
  candidate list for each one, applies `BYSETPOS`, then filters by `DTSTART`,
  `UNTIL`, `COUNT` and `EXDATE`. Because it is a generator, `COUNT=1000000` is
  a stream, not a list, and `--limit` stops it early.

`explain.py`
: Turns a rule into one English sentence, a line per part, and the first
  period's candidates. The point is checkability: the sentence is generated
  from the same parsed fields the engine uses, and the "first period" line lets
  a reader confirm the sentence against real output.

`cli.py`
: `argparse` front end. Its only real decisions are exit codes and the
  guarantee that every `RecurError` is printed with its caret rather than as a
  traceback.

## Three places where the code is more than a transcription

**Week numbering (`week_start`, `weeks_in_year`).** `BYWEEKNO` points at ISO
8601 week numbers, where week 1 is the first week with at least four days in
the year, counted from `WKST`. The code computes the start of week 1 for a
year, counts the weeks between two years' week-1 starts to know whether week 53
exists, and then offsets. It is 20 lines, and it is checked against
`date.isocalendar()` for every week number from 1990 to 2040: 5,322 cases. That
test is the reason `BYWEEKNO` is trusted even though `python-dateutil` disagrees
with it.

**Daylight saving (`to_aware`).** Expansion happens on the wall clock: the rule
is applied to naive datetimes, and a zone is attached at the end. That is what
makes "09:00 every day" stay at 09:00 across a DST change. Two cases have to be
decided, and both are decided in one place:

- A wall-clock time that does not exist (the spring gap) is converted with
  `fold=0`, which lands an hour later, and then round-tripped through UTC so the
  printed label is honest: 02:30 becomes `03:30-04:00`, not `02:30-05:00`.
- A wall-clock time that happens twice (the autumn fold) takes `fold=0`, the
  earlier occurrence.

**Cost (`_fast_forward`, `_EMPTY_PERIOD_BUDGET`, `max_candidates`).** Two
different failure modes need two different answers:

- *Too much in one period.* `FREQ=YEARLY` with every `BY*` part set can generate
  32 million candidates for a single year. `max_candidates` (200,000 by default)
  refuses that immediately instead of allocating it.
- *Nothing for a long time.* `FREQ=SECONDLY;INTERVAL=7;BYMONTH=5` would step
  through 22 million seconds to reach May. `_fast_forward` notices that the
  date parts reject the current day, finds the next day they allow, takes the
  first time of day they allow, and rounds **down** to the period grid (down,
  because the occurrence time inside a period can be later than the period
  start, so rounding up would skip one). If no day in an eight-year lookahead
  matches, the rule can never match and that is reported.

## What the tests are for

The suite is organised by the way a judge can break the program, not by module:

- `test_expand_rfc.py` holds the RFC's own examples. The expected values were
  copied from the RFC text, so a failure means the engine is wrong, not that the
  test was written to match the engine.
- `test_expand_edge.py` holds the cases the RFC does not print: leap days, week
  53, fifth Mondays, positions that do not exist, the documented `BYSETPOS`
  choice.
- `test_timezones.py` holds the DST cases, each with the answer stated in a
  comment.
- `test_hostile.py` holds the refusals, plus fuzzing: 3,000 random strings and
  1,500 mutations of a valid rule, asserting that only `RecurError` escapes.
- `test_cli.py` runs the real command in a subprocess and checks output shape
  and exit codes.
- `tools/differential.py` is not part of the suite (it needs `python-dateutil`).
  It compares the engine with another implementation over random rules and was
  what found four real bugs during the build.

## If someone asks "why not just use python-dateutil?"

Because the point of the entry is the lane: Precision is about correctness under
hostile input with the tests to prove it, and wrapping a library would move the
interesting work into a dependency. Having written it, the comparison is also
useful: the four places where the two disagree (documented in the README) are
places where the RFC is genuinely ambiguous, and being able to say *why* our
answer differs is a better position than copying the more popular one.
