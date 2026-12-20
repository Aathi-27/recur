"""Edge cases the RFC's examples do not reach.

Each test names the case it covers, because the README claims a list of them
and a claim without a test counts against the project.
"""

from __future__ import annotations

import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from recur import RecurLimitError, occurrences, parse_dtstart, parse_rule
from recur.expand import week_start

UTC = ZoneInfo("UTC")


def expand(text, dtstart="20260101T000000", limit=10, tz=None, exdates=(), **kwargs):
    rule = parse_rule(text)
    start, _utc, _date = parse_dtstart(dtstart)
    return [
        value.isoformat()
        for value in occurrences(rule, start, tz=tz, exdates=exdates, limit=limit, **kwargs)
    ]


class LeapYears(unittest.TestCase):
    def test_yearly_on_29_february_only_happens_in_leap_years(self):
        got = expand("FREQ=YEARLY", "20240229T090000", limit=3)
        self.assertEqual(
            got, ["2024-02-29T09:00:00", "2028-02-29T09:00:00", "2032-02-29T09:00:00"]
        )

    def test_monthly_on_29_february_skips_other_months_and_common_years(self):
        got = expand("FREQ=MONTHLY;BYMONTH=2;BYMONTHDAY=29", "20240101T000000", limit=2)
        self.assertEqual(got, ["2024-02-29T00:00:00", "2028-02-29T00:00:00"])

    def test_yearday_366_exists_only_in_leap_years(self):
        got = expand("FREQ=YEARLY;BYYEARDAY=366", "20240101T000000", limit=2)
        self.assertEqual(got, ["2024-12-31T00:00:00", "2028-12-31T00:00:00"])

    def test_last_day_of_february_tracks_the_length_of_the_month(self):
        got = expand("FREQ=MONTHLY;BYMONTH=2;BYMONTHDAY=-1", "20240201T000000", limit=3)
        self.assertEqual(
            got,
            ["2024-02-29T00:00:00", "2025-02-28T00:00:00", "2026-02-28T00:00:00"],
        )


class MonthEnds(unittest.TestCase):
    def test_day_31_is_skipped_in_short_months(self):
        got = expand("FREQ=MONTHLY;BYMONTHDAY=31", "20260101T000000", limit=5)
        self.assertEqual(
            got,
            [
                "2026-01-31T00:00:00",
                "2026-03-31T00:00:00",
                "2026-05-31T00:00:00",
                "2026-07-31T00:00:00",
                "2026-08-31T00:00:00",
            ],
        )

    def test_second_to_last_day(self):
        got = expand("FREQ=MONTHLY;BYMONTHDAY=-2", "20260101T000000", limit=3)
        self.assertEqual(
            got,
            ["2026-01-30T00:00:00", "2026-02-27T00:00:00", "2026-03-30T00:00:00"],
        )

    def test_negative_yearday(self):
        got = expand("FREQ=YEARLY;BYYEARDAY=-1", "20260101T000000", limit=2)
        self.assertEqual(got, ["2026-12-31T00:00:00", "2027-12-31T00:00:00"])

    def test_monthly_interval_crosses_the_year_boundary(self):
        got = expand("FREQ=MONTHLY;INTERVAL=5;BYMONTHDAY=1", "20260101T000000", limit=4)
        self.assertEqual(
            got,
            [
                "2026-01-01T00:00:00",
                "2026-06-01T00:00:00",
                "2026-11-01T00:00:00",
                "2027-04-01T00:00:00",
            ],
        )


class WeekNumbers(unittest.TestCase):
    def test_week_start_matches_isocalendar_for_every_week_1990_to_2040(self):
        checked = 0
        for year in range(1990, 2041):
            total = date(year, 12, 28).isocalendar()[1]
            for number in range(1, total + 1):
                self.assertEqual(
                    week_start(year, number, 0),
                    date.fromisocalendar(year, number, 1),
                    "week %d of %d" % (number, year),
                )
                checked += 1
            for number in range(-1, -total - 1, -1):
                self.assertEqual(
                    week_start(year, number, 0),
                    date.fromisocalendar(year, total + 1 + number, 1),
                    "week %d of %d" % (number, year),
                )
                checked += 1
        self.assertGreater(checked, 5000)

    def test_week_53_does_not_exist_in_a_52_week_year(self):
        self.assertIsNone(week_start(2025, 53, 0))  # 2025 has 52 weeks
        self.assertIsNone(week_start(2025, -53, 0))
        self.assertIsNotNone(week_start(2026, 53, 0))  # 2026 has 53 weeks

    def test_byweekno_matches_isocalendar_over_a_decade(self):
        start = datetime(2000, 1, 1)
        for week in (1, 2, 20, 52, 53):
            want = []
            for year in range(2000, 2011):
                total = date(year, 12, 28).isocalendar()[1]
                if week > total:
                    continue
                day = date.fromisocalendar(year, week, 1)
                if datetime(day.year, day.month, day.day) >= start:
                    want.append(day.isoformat())
            got = [
                value.date().isoformat()
                for value in occurrences(
                    parse_rule(
                        "FREQ=YEARLY;BYWEEKNO=%d;BYDAY=MO;UNTIL=20110101T000000" % week
                    ),
                    start,
                    limit=40,
                )
            ]
            with self.subTest(week=week):
                self.assertEqual(got, sorted(set(want)))

    def test_byweekno_week_that_starts_in_the_previous_year(self):
        # Week 1 of 2008 starts on 31 December 2007.
        got = expand("FREQ=YEARLY;BYWEEKNO=1;BYDAY=MO", "20080101T000000", limit=1)
        # Week 1 of 2008 starts on 31 December 2007, before DTSTART, so the
        # first Monday the rule can offer is the one in week 1 of 2009.
        self.assertEqual(got, ["2008-12-29T00:00:00"])
        got = expand("FREQ=YEARLY;BYWEEKNO=1;BYDAY=MO", "20070101T000000", limit=2)
        self.assertEqual(got, ["2007-01-01T00:00:00", "2007-12-31T00:00:00"])

    def test_byweekno_without_byday_returns_the_whole_week(self):
        got = expand("FREQ=YEARLY;BYWEEKNO=20", "19970101T000000", limit=7)
        self.assertEqual(len(got), 7)
        self.assertEqual(got[0], "1997-05-12T00:00:00")
        self.assertEqual(got[-1], "1997-05-18T00:00:00")


class BySetPos(unittest.TestCase):
    def test_last_workday_of_the_month(self):
        got = expand(
            "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", "20260101T000000", limit=3
        )
        self.assertEqual(
            got,
            ["2026-01-30T00:00:00", "2026-02-27T00:00:00", "2026-03-31T00:00:00"],
        )

    def test_first_and_last_candidate(self):
        got = expand("FREQ=MONTHLY;BYDAY=MO;BYSETPOS=1,-1", "20260101T000000", limit=4)
        self.assertEqual(
            got,
            [
                "2026-01-05T00:00:00",
                "2026-01-26T00:00:00",
                "2026-02-02T00:00:00",
                "2026-02-23T00:00:00",
            ],
        )

    def test_position_outside_the_period_is_skipped(self):
        # Each month has exactly one candidate, so position 2 never exists and
        # the rule produces nothing at all.
        with self.assertRaises(RecurLimitError):
            expand("FREQ=MONTHLY;BYDAY=2MO;BYSETPOS=2", "20260101T000000", limit=2)

    def test_position_before_dtstart_produces_nothing_in_the_first_period(self):
        # Documented behaviour: BYSETPOS counts positions in the whole period,
        # so the first Thursday (the 1st) is position 1 even though it is
        # before DTSTART, and position 1 is therefore skipped in January.
        got = expand("FREQ=MONTHLY;BYDAY=TH;BYSETPOS=1", "20260115T000000", limit=2)
        self.assertEqual(got, ["2026-02-05T00:00:00", "2026-03-05T00:00:00"])


class ByDayShapes(unittest.TestCase):
    def test_numbered_and_plain_weekdays_together(self):
        # RFC 5545's grammar allows this; python-dateutil returns nothing.
        got = expand("FREQ=MONTHLY;BYDAY=2TU,FR", "20260101T000000", limit=6)
        self.assertEqual(
            got,
            [
                "2026-01-02T00:00:00",
                "2026-01-09T00:00:00",
                "2026-01-13T00:00:00",
                "2026-01-16T00:00:00",
                "2026-01-23T00:00:00",
                "2026-01-30T00:00:00",
            ],
        )

    def test_numbered_byday_with_bymonthday_is_an_intersection(self):
        got = expand("FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13", "20260101T000000", limit=2)
        self.assertEqual(got, ["2026-02-13T00:00:00", "2026-03-13T00:00:00"])

    def test_fifth_weekday_skips_months_without_one(self):
        got = expand("FREQ=MONTHLY;BYDAY=5MO", "20260101T000000", limit=3)
        self.assertEqual(
            got,
            ["2026-03-30T00:00:00", "2026-06-29T00:00:00", "2026-08-31T00:00:00"],
        )

    def test_wkst_moves_the_weekly_boundary(self):
        monday = expand("FREQ=WEEKLY;INTERVAL=2;BYDAY=WE;WKST=MO", "20260101T000000", limit=3)
        thursday = expand("FREQ=WEEKLY;INTERVAL=2;BYDAY=WE;WKST=TH", "20260101T000000", limit=3)
        self.assertNotEqual(monday, thursday)


class CountingAndStopping(unittest.TestCase):
    def test_until_is_inclusive(self):
        got = expand("FREQ=DAILY;UNTIL=20260103T000000", "20260101T000000", limit=10)
        self.assertEqual(
            got,
            ["2026-01-01T00:00:00", "2026-01-02T00:00:00", "2026-01-03T00:00:00"],
        )

    def test_count_applies_before_exdates(self):
        got = expand(
            "FREQ=DAILY;COUNT=3",
            "20260101T000000",
            limit=10,
            exdates=("20260102T000000",),
        )
        self.assertEqual(got, ["2026-01-01T00:00:00", "2026-01-03T00:00:00"])

    def test_exdate_can_remove_everything(self):
        got = expand(
            "FREQ=DAILY;COUNT=2",
            "20260101T000000",
            limit=10,
            exdates=("20260101T000000", "20260102T000000"),
        )
        self.assertEqual(got, [])

    def test_limit_caps_the_output_not_the_rule(self):
        got = expand("FREQ=DAILY", "20260101T000000", limit=3)
        self.assertEqual(len(got), 3)

    def test_large_count_is_streamed_not_stored(self):
        got = expand("FREQ=SECONDLY;COUNT=1000000", "20260101T000000", limit=3)
        self.assertEqual(
            got,
            [
                "2026-01-01T00:00:00",
                "2026-01-01T00:00:01",
                "2026-01-01T00:00:02",
            ],
        )

    def test_rule_that_cannot_match_says_so(self):
        with self.assertRaises(RecurLimitError):
            expand("FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", "20260101T000000", limit=1)

    def test_secondly_rule_with_a_month_filter_still_finds_the_month(self):
        got = expand("FREQ=SECONDLY;INTERVAL=7;BYMONTH=5", "20261220T000000", limit=1)
        self.assertEqual(got, ["2027-05-01T00:00:06"])

    def test_expansion_stops_at_the_year_9999(self):
        got = expand("FREQ=YEARLY", "99981231T000000", limit=5)
        self.assertEqual(got, ["9998-12-31T00:00:00", "9999-12-31T00:00:00"])


if __name__ == "__main__":
    unittest.main()
