"""Time zone behaviour: wall clock expansion, daylight-saving gaps and folds.

These are the cases a calendar tool gets wrong in production, so each one has a
name and a documented answer.
"""

from __future__ import annotations

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from recur import occurrences, parse_dtstart, parse_rule, to_aware

NY = ZoneInfo("America/New_York")
KOLKATA = ZoneInfo("Asia/Kolkata")


def expand(text, dtstart, tz, limit=5, exdates=()):
    rule = parse_rule(text)
    start, _utc, _date = parse_dtstart(dtstart)
    return [
        value.isoformat()
        for value in occurrences(rule, start, tz=tz, exdates=exdates, limit=limit)
    ]


class WallClock(unittest.TestCase):
    def test_daily_rule_keeps_the_local_hour_across_a_dst_change(self):
        got = expand("FREQ=DAILY;BYHOUR=9", "20260306T090000", NY, limit=4)
        self.assertEqual(
            got,
            [
                "2026-03-06T09:00:00-05:00",
                "2026-03-07T09:00:00-05:00",
                "2026-03-08T09:00:00-04:00",
                "2026-03-09T09:00:00-04:00",
            ],
        )

    def test_weekly_rule_keeps_the_local_hour_across_a_dst_change(self):
        got = expand("FREQ=WEEKLY;BYDAY=MO", "20260223T090000", NY, limit=3)
        self.assertEqual(
            got,
            [
                "2026-02-23T09:00:00-05:00",
                "2026-03-02T09:00:00-05:00",
                "2026-03-09T09:00:00-04:00",
            ],
        )

    def test_a_zone_without_dst_never_changes_offset(self):
        got = expand("FREQ=MONTHLY;BYMONTHDAY=1", "20260101T000000", KOLKATA, limit=3)
        self.assertEqual(
            got,
            [
                "2026-01-01T00:00:00+05:30",
                "2026-02-01T00:00:00+05:30",
                "2026-03-01T00:00:00+05:30",
            ],
        )


class DaylightSavingGaps(unittest.TestCase):
    def test_a_time_inside_the_spring_gap_moves_forward(self):
        # 2026-03-08: New York jumps from 02:00 EST to 03:00 EDT, so 02:30
        # does not exist.  Documented policy: move forward by the gap.
        got = expand("FREQ=DAILY;BYHOUR=2;BYMINUTE=30", "20260306T023000", NY, limit=3)
        self.assertEqual(
            got,
            [
                "2026-03-06T02:30:00-05:00",
                "2026-03-07T02:30:00-05:00",
                "2026-03-08T03:30:00-04:00",
            ],
        )

    def test_the_gap_shift_is_visible_in_utc(self):
        value = to_aware(datetime(2026, 3, 8, 2, 30), NY)
        self.assertEqual(value.isoformat(), "2026-03-08T03:30:00-04:00")
        self.assertEqual(value.astimezone(ZoneInfo("UTC")).isoformat(), "2026-03-08T07:30:00+00:00")


class DaylightSavingFolds(unittest.TestCase):
    def test_a_time_inside_the_autumn_fold_takes_the_first_offset(self):
        # 2026-11-01: 01:30 happens twice in New York.  Documented policy: the
        # first, earlier occurrence (EDT, -04:00).
        got = expand("FREQ=DAILY;BYHOUR=1;BYMINUTE=30", "20261031T013000", NY, limit=3)
        self.assertEqual(
            got,
            [
                "2026-10-31T01:30:00-04:00",
                "2026-11-01T01:30:00-04:00",
                "2026-11-02T01:30:00-05:00",
            ],
        )


class UntilAndExdateAcrossZones(unittest.TestCase):
    def test_until_in_utc_is_compared_as_an_instant(self):
        # 12:00Z on 2 September is 08:00 in New York, so a 09:00 local rule
        # stops before that day's occurrence.
        got = expand(
            "FREQ=DAILY;UNTIL=20260902T120000Z", "20260831T090000", NY, limit=10
        )
        self.assertEqual(
            got,
            ["2026-08-31T09:00:00-04:00", "2026-09-01T09:00:00-04:00"],
        )

    def test_until_without_z_is_local(self):
        got = expand("FREQ=DAILY;UNTIL=20260902T090000", "20260831T090000", NY, limit=10)
        self.assertEqual(len(got), 3)

    def test_exdate_given_in_utc_removes_the_matching_local_occurrence(self):
        got = expand(
            "FREQ=DAILY",
            "20260901T090000",
            NY,
            limit=3,
            exdates=("20260902T130000Z",),
        )
        self.assertEqual(
            got,
            [
                "2026-09-01T09:00:00-04:00",
                "2026-09-03T09:00:00-04:00",
                "2026-09-04T09:00:00-04:00",
            ],
        )


if __name__ == "__main__":
    unittest.main()
