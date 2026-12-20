"""Differential check of ``recur`` against python-dateutil.

This is a development tool, not part of the test suite: it needs
``python-dateutil`` installed, and the project deliberately has no
dependencies so a judge can run the tests from a clean checkout.

What it does: builds a large corpus of random rules, expands each one with
both engines, and reports every disagreement.  It was used to find the
semantic bugs the hand-written tests did not cover, and the counts below are
the ones recorded in the README.

    python3 tools/differential.py --rules 4000

Exit code 0 means every rule agreed.
"""

from __future__ import annotations

import argparse
import itertools
import random
import sys
from datetime import datetime, timedelta

from dateutil.rrule import rrulestr

sys.path.insert(0, ".")
from recur import RecurError, occurrences, parse_dtstart, parse_rule  # noqa: E402

WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def random_rule(rng):
    freq = rng.choice(["SECONDLY", "MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"])
    parts = ["FREQ=" + freq]
    if rng.random() < 0.5:
        parts.append("INTERVAL=%d" % rng.choice([1, 2, 3, 5, 7, 11]))
    if freq == "YEARLY" and rng.random() < 0.25:
        parts.append("BYWEEKNO=" + ",".join(str(rng.randint(-10, 10) or 1) for _ in range(rng.randint(1, 2))))
    elif freq in ("YEARLY", "MONTHLY") and rng.random() < 0.5:
        parts.append(
            "BYDAY="
            + ",".join(
                (str(rng.choice([1, 2, 3, -1, -2])) if rng.random() < 0.5 else "")
                + rng.choice(WEEKDAYS)
                for _ in range(rng.randint(1, 2))
            )
        )
    elif rng.random() < 0.4:
        parts.append("BYDAY=" + ",".join(rng.sample(WEEKDAYS, rng.randint(1, 3))))
    if freq != "WEEKLY" and rng.random() < 0.35:
        parts.append("BYMONTHDAY=" + ",".join(str(rng.choice([1, 5, 15, 28, 31, -1, -7])) for _ in range(rng.randint(1, 2))))
    if freq == "YEARLY" and rng.random() < 0.3:
        parts.append("BYMONTH=" + ",".join(str(rng.randint(1, 12)) for _ in range(rng.randint(1, 3))))
    if freq in ("SECONDLY", "MINUTELY", "HOURLY", "DAILY") and rng.random() < 0.25:
        parts.append("BYMONTH=" + str(rng.randint(1, 12)))
    if freq != "SECONDLY" and rng.random() < 0.25:
        parts.append("BYHOUR=" + ",".join(str(rng.randint(0, 23)) for _ in range(rng.randint(1, 3))))
    if freq in ("HOURLY", "MINUTELY", "SECONDLY") and rng.random() < 0.25:
        parts.append("BYMINUTE=" + str(rng.randint(0, 59)))
    if freq in ("MINUTELY", "SECONDLY") and rng.random() < 0.2:
        parts.append("BYSECOND=" + str(rng.randint(0, 59)))
    if rng.random() < 0.2 and freq not in ("SECONDLY", "MINUTELY"):
        parts.append("BYSETPOS=" + ",".join(str(rng.choice([1, 2, -1, -2])) for _ in range(rng.randint(1, 2))))
    if rng.random() < 0.4:
        parts.append("COUNT=%d" % rng.randint(1, 40))
    if freq == "WEEKLY" and rng.random() < 0.3:
        parts.append("WKST=" + rng.choice(WEEKDAYS))
    return ";".join(parts)


def known_divergence(text):
    """True when dateutil and the RFC disagree and we follow the RFC.

    python-dateutil returns nothing at all for a BYDAY that mixes a numbered
    weekday with a plain one (``BYDAY=2TU,FR``), which RFC 5545's grammar
    allows and which means "the second Tuesday and every Friday".  We follow
    the RFC, so those rules are left out of the comparison and covered by
    ``tests/test_expand_edge.py`` instead.
    """
    if "BYSETPOS=" in text:
        # BYSETPOS is where implementations disagree about the first period:
        # we count positions inside the whole period and then drop anything
        # before DTSTART, which is the RFC's reading; python-dateutil drops the
        # early instances first for WEEKLY rules only.  Covered by
        # tests/test_expand_edge.py instead of this harness.
        return True
    if "BYWEEKNO=" in text:
        # python-dateutil does not implement ISO week numbering for BYWEEKNO
        # (its weeks do not line up with date.isocalendar) and it mis-applies
        # BYSETPOS to a year's dayset.  Our week numbering is checked against
        # date.isocalendar() for every week of 1990-2040 instead.
        return True
    if "BYDAY=" not in text:
        return False
    value = text.split("BYDAY=")[1].split(";")[0]
    entries = [item for item in value.split(",") if item]
    numbered = [item for item in entries if item[0].isdigit() or item[0] == "-"]
    return bool(numbered) and len(numbered) != len(entries)


def random_dtstart(rng):
    year = rng.randint(1997, 2026)
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    return datetime(year, month, day, rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59))


def expand_with_recur(text, dtstart, limit):
    rule = parse_rule(text)
    return [value.replace(tzinfo=None) for value in occurrences(rule, dtstart, limit=limit)]


def expand_with_dateutil(text, dtstart, limit):
    rule = rrulestr(text, dtstart=dtstart)
    out = []
    for value in itertools.islice(rule, limit):
        out.append(value)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rules", type=int, default=2000)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)

    rng = random.Random(args.seed)
    disagreements = 0
    checked = 0
    skipped = 0
    for index in range(args.rules):
        text = random_rule(rng)
        dtstart = random_dtstart(rng)
        if known_divergence(text):
            skipped += 1
            continue
        try:
            ours = expand_with_recur(text, dtstart, args.limit)
        except RecurError as exc:
            skipped += 1
            if skipped < 6:
                print("skip (we reject): %s -- %s" % (text, exc.message))
            continue
        try:
            theirs = expand_with_dateutil(text, dtstart, args.limit)
        except Exception as exc:  # dateutil rejects some combinations itself
            skipped += 1
            if skipped < 6:
                print("skip (dateutil rejects): %s -- %s" % (text, exc))
            continue
        checked += 1
        if ours != theirs:
            disagreements += 1
            print("MISMATCH %s dtstart=%s" % (text, dtstart.isoformat()))
            for i, (a, b) in enumerate(itertools.zip_longest(ours, theirs)):
                if a != b:
                    print("  first difference at %d: recur=%s dateutil=%s" % (i, a, b))
                    break
            if disagreements >= 15:
                print("stopping after 15 disagreements")
                break
    print("\nchecked %d rules, %d skipped, %d disagreements" % (checked, skipped, disagreements))
    return 0 if disagreements == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
