"""Tests for the command line: output shape and exit codes."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args):
    return subprocess.run(
        [sys.executable, "-m", "recur", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


class Expand(unittest.TestCase):
    def test_prints_one_iso_line_per_occurrence(self):
        result = run(
            "expand", "--rrule", "FREQ=MONTHLY;BYDAY=-1FR", "--dtstart", "20260101T0900", "--count", "3"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.split(),
            ["2026-01-30T09:00:00", "2026-02-27T09:00:00", "2026-03-27T09:00:00"],
        )

    def test_json_output(self):
        result = run(
            "expand", "--rrule", "FREQ=DAILY", "--dtstart", "2026-01-01", "--count", "2", "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), ["2026-01-01T00:00:00", "2026-01-02T00:00:00"])

    def test_table_output_names_the_weekday(self):
        result = run(
            "expand", "--rrule", "FREQ=WEEKLY;BYDAY=MO", "--dtstart", "20260101", "--count", "1",
            "--format", "table",
        )
        self.assertIn("Mon", result.stdout)

    def test_limit_caps_the_output(self):
        result = run("expand", "--rrule", "FREQ=DAILY", "--dtstart", "20260101", "--limit", "4")
        self.assertEqual(len(result.stdout.strip().splitlines()), 4)

    def test_time_zone_is_applied(self):
        result = run(
            "expand", "--rrule", "FREQ=DAILY", "--dtstart", "20260101T0900", "--tz", "Asia/Kolkata",
            "--count", "1",
        )
        self.assertEqual(result.stdout.strip(), "2026-01-01T09:00:00+05:30")

    def test_exdate_removes_an_occurrence(self):
        result = run(
            "expand", "--rrule", "FREQ=DAILY;COUNT=3", "--dtstart", "20260101",
            "--exdate", "20260102T000000", "--count", "3",
        )
        self.assertEqual(
            result.stdout.split(), ["2026-01-01T00:00:00", "2026-01-03T00:00:00"]
        )

    def test_invalid_rule_exits_2_with_a_caret(self):
        result = run("expand", "--rrule", "FREQ=WEEKLY;BYMONTHDAY=1", "--dtstart", "20260101")
        self.assertEqual(result.returncode, 2)
        self.assertIn("^", result.stderr)

    def test_rule_that_cannot_match_exits_3(self):
        result = run("expand", "--rrule", "FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", "--dtstart", "20260101")
        self.assertEqual(result.returncode, 3)
        self.assertIn("cannot match", result.stderr)

    def test_unknown_time_zone_exits_2(self):
        result = run("expand", "--rrule", "FREQ=DAILY", "--dtstart", "20260101", "--tz", "Mars/Olympus")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown time zone", result.stderr)


class Next(unittest.TestCase):
    def test_next_from_a_moment(self):
        result = run(
            "next", "--rrule", "FREQ=WEEKLY;BYDAY=TU,TH", "--dtstart", "20260101T0900",
            "--from", "2026-06-01T00:00", "-n", "2",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.split(), ["2026-06-02T09:00:00", "2026-06-04T09:00:00"]
        )

    def test_next_respects_a_time_zone(self):
        result = run(
            "next", "--rrule", "FREQ=DAILY", "--dtstart", "20260101T0900",
            "--tz", "America/New_York", "--from", "2026-03-08T00:00", "-n", "1",
        )
        self.assertEqual(result.stdout.strip(), "2026-03-08T09:00:00-04:00")


class Validate(unittest.TestCase):
    def test_valid_rule_reports_the_first_occurrence(self):
        result = run("validate", "--rrule", "FREQ=MONTHLY;BYDAY=1MO", "--dtstart", "20260101")
        self.assertEqual(result.returncode, 0)
        self.assertIn("ok:", result.stdout)
        self.assertIn("first occurrence", result.stdout)

    def test_rule_that_cannot_match_is_reported(self):
        result = run("validate", "--rrule", "FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", "--dtstart", "20260101")
        self.assertEqual(result.returncode, 0)
        self.assertIn("cannot match", result.stdout)

    def test_leap_day_note(self):
        result = run("validate", "--rrule", "FREQ=YEARLY", "--dtstart", "20240229")
        self.assertIn("leap years", result.stdout)


class Explain(unittest.TestCase):
    def test_explains_in_words(self):
        result = run(
            "explain", "--rrule", "FREQ=MONTHLY;INTERVAL=2;BYDAY=1SU,-1SU",
            "--dtstart", "20260101T0900",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Reads as:", result.stdout)
        self.assertIn("first Sunday", result.stdout)
        self.assertIn("First period", result.stdout)

    def test_json_explain(self):
        result = run("explain", "--rrule", "FREQ=DAILY", "--dtstart", "20260101", "--json")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["rule"], "RRULE:FREQ=DAILY")
        self.assertIn("Reads as:", payload["text"])


class Invocation(unittest.TestCase):
    def test_no_arguments_is_a_usage_error(self):
        result = run()
        self.assertEqual(result.returncode, 2)

    def test_help_lists_the_subcommands(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0)
        for name in ("expand", "next", "validate", "explain"):
            self.assertIn(name, result.stdout)


if __name__ == "__main__":
    unittest.main()
