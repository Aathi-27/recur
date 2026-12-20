"""Tests for the parser: what it accepts, what it refuses, and how it says so."""

from __future__ import annotations

import unittest
from datetime import datetime

from recur import RecurError, parse_dtstart, parse_rule


class Accepts(unittest.TestCase):
    def test_minimal_rule(self):
        rule = parse_rule("FREQ=DAILY")
        self.assertEqual(rule.freq, "DAILY")
        self.assertEqual(rule.interval, 1)
        self.assertIsNone(rule.count)
        self.assertIsNone(rule.until)
        self.assertEqual(rule.wkst, "MO")

    def test_rrule_prefix_is_allowed(self):
        self.assertEqual(parse_rule("RRULE:FREQ=WEEKLY").freq, "WEEKLY")

    def test_names_are_case_insensitive(self):
        rule = parse_rule("freq=monthly;byday=-1fr;wkst=su")
        self.assertEqual(rule.freq, "MONTHLY")
        self.assertEqual(rule.byday, ((-1, "FR"),))
        self.assertEqual(rule.wkst, "SU")

    def test_whitespace_around_parts_is_ignored(self):
        rule = parse_rule("  FREQ=WEEKLY ; BYDAY = MO,TU ")
        self.assertEqual(rule.byday, ((None, "MO"), (None, "TU")))

    def test_full_rule(self):
        rule = parse_rule(
            "FREQ=YEARLY;INTERVAL=2;COUNT=10;BYMONTH=1,6;BYDAY=1MO,-1FR;"
            "BYHOUR=9;BYMINUTE=0;BYSECOND=0;WKST=SU"
        )
        self.assertEqual(rule.freq, "YEARLY")
        self.assertEqual(rule.interval, 2)
        self.assertEqual(rule.count, 10)
        self.assertEqual(rule.bymonth, (1, 6))
        self.assertEqual(rule.byday, ((1, "MO"), (-1, "FR")))
        self.assertEqual(rule.byhour, (9,))
        self.assertEqual(rule.wkst, "SU")

    def test_until_utc(self):
        rule = parse_rule("FREQ=DAILY;UNTIL=20261231T235959Z")
        self.assertTrue(rule.until_is_utc)
        self.assertEqual(rule.until, datetime(2026, 12, 31, 23, 59, 59))

    def test_until_date_only(self):
        rule = parse_rule("FREQ=DAILY;UNTIL=20261231")
        self.assertEqual(rule.until, datetime(2026, 12, 31))
        self.assertFalse(rule.until_is_utc)

    def test_values_are_deduplicated(self):
        rule = parse_rule("FREQ=MONTHLY;BYDAY=MO,MO,TU;BYMONTHDAY=1,1")
        self.assertEqual(rule.byday, ((None, "MO"), (None, "TU")))
        self.assertEqual(rule.bymonthday, (1,))

    def test_to_line_round_trips(self):
        text = "FREQ=MONTHLY;INTERVAL=2;COUNT=5;BYDAY=1SU,-1SU;BYHOUR=9;WKST=SU"
        self.assertEqual(
            parse_rule(text).to_line(),
            "RRULE:FREQ=MONTHLY;INTERVAL=2;COUNT=5;BYHOUR=9;BYDAY=1SU,-1SU;WKST=SU",
        )

    def test_dtstart_ical_and_iso(self):
        cases = {
            "20261218T180000": (datetime(2026, 12, 18, 18, 0), False, False),
            "20261218T180000Z": (datetime(2026, 12, 18, 18, 0), True, False),
            "20261218": (datetime(2026, 12, 18), False, True),
            "2026-12-18T18:00": (datetime(2026, 12, 18, 18, 0), False, False),
            "2026-12-18": (datetime(2026, 12, 18), False, True),
            "2026-12-18 18:00:30": (datetime(2026, 12, 18, 18, 0, 30), False, False),
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_dtstart(text), want)


class Refuses(unittest.TestCase):
    def assert_rejects(self, text, fragment, position_at=None):
        with self.assertRaises(RecurError) as caught:
            parse_rule(text)
        error = caught.exception
        self.assertIn(fragment, error.message)
        if position_at is not None:
            self.assertEqual(
                error.position,
                text.index(position_at),
                "caret should point at %r in %r" % (position_at, text),
            )
        if text:
            self.assertIn("^", error.render())
        return error

    def test_empty(self):
        self.assert_rejects("", "empty")

    def test_only_spaces(self):
        self.assert_rejects("   ", "empty")

    def test_missing_freq(self):
        self.assert_rejects("COUNT=5", "FREQ is required")

    def test_unknown_frequency(self):
        self.assert_rejects("FREQ=FORTNIGHTLY", "is not a frequency", "FORTNIGHTLY")

    def test_unknown_part(self):
        self.assert_rejects("FREQ=DAILY;BYWEEK=3", "unknown part BYWEEK", "BYWEEK")

    def test_part_without_equals(self):
        self.assert_rejects("FREQ=DAILY;BYDAY", "has no '='", "BYDAY")

    def test_part_without_value(self):
        self.assert_rejects("FREQ=DAILY;BYDAY=", "BYDAY has no value")

    def test_empty_part(self):
        self.assert_rejects("FREQ=DAILY;;COUNT=2", "empty part")

    def test_duplicate_part(self):
        self.assert_rejects("FREQ=DAILY;FREQ=WEEKLY", "FREQ is given twice", "FREQ=WEEKLY")

    def test_count_and_until_together(self):
        self.assert_rejects(
            "FREQ=DAILY;COUNT=3;UNTIL=20261231T000000Z",
            "COUNT and UNTIL cannot both be set",
            "UNTIL",
        )

    def test_interval_zero(self):
        self.assert_rejects("FREQ=DAILY;INTERVAL=0", "INTERVAL must be at least 1", "0")

    def test_interval_not_a_number(self):
        self.assert_rejects("FREQ=DAILY;INTERVAL=two", "is not a whole number", "two")

    def test_interval_too_large(self):
        self.assert_rejects("FREQ=DAILY;INTERVAL=9999999", "larger than this tool accepts")

    def test_count_zero(self):
        self.assert_rejects("FREQ=DAILY;COUNT=0", "COUNT must be at least 1")

    def test_until_not_a_date(self):
        self.assert_rejects("FREQ=DAILY;UNTIL=2026-13-45", "is not a date or date-time")

    def test_byday_bad_weekday(self):
        self.assert_rejects("FREQ=WEEKLY;BYDAY=XX", "is not a weekday", "XX")

    def test_byday_ordinal_zero(self):
        self.assert_rejects("FREQ=MONTHLY;BYDAY=0MO", "ordinal 0", "0MO")

    def test_byday_ordinal_too_big(self):
        self.assert_rejects("FREQ=MONTHLY;BYDAY=54MO", "outside 1..53")

    def test_numbered_byday_needs_monthly_or_yearly(self):
        self.assert_rejects(
            "FREQ=WEEKLY;BYDAY=1MO", "needs FREQ=MONTHLY or FREQ=YEARLY", "BYDAY"
        )

    def test_byweekno_only_yearly(self):
        self.assert_rejects("FREQ=MONTHLY;BYWEEKNO=3", "only valid with FREQ=YEARLY", "BYWEEKNO")

    def test_byyearday_not_with_daily(self):
        self.assert_rejects("FREQ=DAILY;BYYEARDAY=100", "cannot be used with FREQ=DAILY")

    def test_bymonthday_not_with_weekly(self):
        self.assert_rejects("FREQ=WEEKLY;BYMONTHDAY=3", "cannot be used with FREQ=WEEKLY")

    def test_bysetpos_alone(self):
        self.assert_rejects(
            "FREQ=MONTHLY;BYSETPOS=-1", "BYSETPOS needs another BY part", "BYSETPOS"
        )

    def test_monthday_out_of_range(self):
        self.assert_rejects("FREQ=MONTHLY;BYMONTHDAY=32", "out of range", "32")

    def test_monthday_zero(self):
        self.assert_rejects("FREQ=MONTHLY;BYMONTHDAY=0", "is not a legal value", "0")

    def test_month_zero(self):
        self.assert_rejects("FREQ=YEARLY;BYMONTH=0", "out of range", "0")

    def test_hour_out_of_range(self):
        self.assert_rejects("FREQ=DAILY;BYHOUR=24", "out of range", "24")

    def test_second_out_of_range(self):
        self.assert_rejects("FREQ=DAILY;BYSECOND=61", "out of range", "61")

    def test_empty_list_item(self):
        self.assert_rejects("FREQ=DAILY;BYHOUR=9,,10", "empty value in its list")

    def test_wkst_not_a_weekday(self):
        self.assert_rejects("FREQ=WEEKLY;WKST=XX", "is not a weekday")

    def test_dtstart_garbage(self):
        with self.assertRaises(RecurError):
            parse_dtstart("tomorrow")

    def test_dtstart_impossible_date(self):
        with self.assertRaises(RecurError):
            parse_dtstart("20260231")

    def test_rule_that_is_not_text(self):
        with self.assertRaises(RecurError):
            parse_rule(42)

    def test_rrule_without_colon(self):
        self.assert_rejects("RRULE FREQ=DAILY", "unknown part")


class CaretPlacement(unittest.TestCase):
    def test_caret_lines_up_under_the_value(self):
        text = "FREQ=WEEKLY;BYDAY=XX"
        with self.assertRaises(RecurError) as caught:
            parse_rule(text)
        rendered = caught.exception.render().splitlines()
        self.assertEqual(rendered[1].strip(), text)
        self.assertEqual(rendered[2].index("^"), 2 + text.index("XX"))
        self.assertEqual(rendered[2].count("^"), 2)

    def test_caret_survives_a_prefix(self):
        text = "RRULE:FREQ=WEEKLY;BYMONTHDAY=1"
        with self.assertRaises(RecurError) as caught:
            parse_rule(text)
        rendered = caught.exception.render().splitlines()
        self.assertEqual(rendered[2].index("^"), 2 + text.index("BYMONTHDAY"))


if __name__ == "__main__":
    unittest.main()
