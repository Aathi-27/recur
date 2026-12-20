"""Hostile input: nothing but RecurError may escape, and nothing may hang.

Judges are told to feed a program "empty, malformed, huge or ambiguous"
inputs, so these tests treat that as the specification.  The fuzz test is the
important one: it asserts the *type* of every failure, not its message, so it
keeps working while the wording changes.
"""

from __future__ import annotations

import random
import time
import unittest
from datetime import datetime

from recur import RecurError, RecurLimitError, occurrences, parse_dtstart, parse_rule

# Rules that must be refused, with the fragment the message has to contain.
BAD_RULES = [
    ("", "empty"),
    (";", "empty part"),
    ("FREQ", "has no '='"),
    ("FREQ=", "no value"),
    ("=DAILY", "missing its name"),
    ("FREQ=DAILY;", "empty part"),
    ("FREQ=DAILY;COUNT=", "no value"),
    ("FREQ=DAILY;COUNT=-1", "at least 1"),
    ("FREQ=DAILY;COUNT=1.5", "not a whole number"),
    ("FREQ=DAILY;INTERVAL=", "no value"),
    ("FREQ=DAILY;UNTIL=", "no value"),
    ("FREQ=DAILY;UNTIL=2026", "not a date"),
    ("FREQ=DAILY;UNTIL=20261301", "is not a date or date-time"),
    ("FREQ=DAILY;BYDAY=", "no value"),
    ("FREQ=DAILY;BYDAY=MONDAY", "not a weekday"),
    ("FREQ=DAILY;BYDAY=1", "not a weekday"),
    ("FREQ=MONTHLY;BYDAY=+0MO", "ordinal 0"),
    ("FREQ=MONTHLY;BYMONTHDAY=0", "not a legal value"),
    ("FREQ=MONTHLY;BYMONTHDAY=99", "out of range"),
    ("FREQ=YEARLY;BYYEARDAY=0", "not a legal value"),
    ("FREQ=YEARLY;BYYEARDAY=367", "out of range"),
    ("FREQ=YEARLY;BYWEEKNO=0", "not a legal value"),
    ("FREQ=YEARLY;BYWEEKNO=54", "out of range"),
    ("FREQ=DAILY;BYHOUR=-1", "out of range"),
    ("FREQ=DAILY;BYMINUTE=60", "out of range"),
    ("FREQ=DAILY;BYSECOND=61", "out of range"),
    ("FREQ=MONTHLY;BYSETPOS=0", "not a legal value"),
    ("FREQ=DAILY;BYDAY=MO;BYDAY=TU", "given twice"),
    ("FREQ=DAILY;FREQ=DAILY", "given twice"),
    ("FREQ=DAILY;WKST=MO,SU", "not a weekday"),
    ("FREQ=DAILY;X-FOO=1", "unknown part"),
    ("FREQ=DAILY;BYDAY=MO;BYSETPOS=1;COUNT=2;UNTIL=20260101T000000", "cannot both be set"),
    ("RRULE", "must be followed by a colon"),
    ("\x00", "has no '='"),
    ("FREQ=DAILY;\x00=1", "unknown part"),
    ("FREQ=DAILY;BYDAY=MO\x00", "not a weekday"),
    ("FREQ=ЕЖЕДНЕВНО", "is not a frequency"),
    ("FREQ=DAILY;BYHOUR=9,9,9,9,9", None),  # valid: duplicates are collapsed
]


class MalformedRules(unittest.TestCase):
    def test_every_bad_rule_is_refused_with_a_useful_message(self):
        for text, fragment in BAD_RULES:
            with self.subTest(text=text):
                try:
                    rule = parse_rule(text)
                except RecurError as error:
                    if fragment is not None:
                        self.assertIn(fragment, error.message)
                    self.assertTrue(error.render().startswith("error: "))
                else:
                    self.assertIsNone(fragment, "expected a refusal for %r" % text)
                    self.assertEqual(rule.byhour, (9,))

    def test_bad_start_values_are_refused(self):
        for text in ("", " ", "2026", "2026-02-30", "20261301", "18:00", None, 3.5):
            with self.subTest(text=text):
                with self.assertRaises(RecurError):
                    parse_dtstart(text)


class HugeInputs(unittest.TestCase):
    def test_a_very_long_rule_is_refused_quickly(self):
        started = time.time()
        with self.assertRaises(RecurError):
            parse_rule("FREQ=DAILY;BYDAY=" + "MO," * 20000 + "XX")
        self.assertLess(time.time() - started, 2.0)

    def test_a_huge_count_is_refused(self):
        with self.assertRaises(RecurError):
            parse_rule("FREQ=DAILY;COUNT=99999999999999999999")

    def test_a_rule_that_explodes_inside_one_period_is_refused(self):
        # 12 months x 31 days x 24 hours x 60 minutes x 60 seconds per year.
        with self.assertRaises(RecurLimitError):
            rule = parse_rule(
                "FREQ=YEARLY;BYMONTH=1,2,3,4,5,6,7,8,9,10,11,12;"
                "BYMONTHDAY=1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31;"
                "BYHOUR=0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23;"
                "BYMINUTE=0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,"
                "31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59;"
                "BYSECOND=0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,"
                "31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59"
            )
            for _ in occurrences(rule, datetime(2026, 1, 1), limit=1):
                break

    def test_a_sparse_secondly_rule_answers_instead_of_hanging(self):
        started = time.time()
        rule = parse_rule("FREQ=SECONDLY;INTERVAL=7;BYMONTH=5;BYMONTHDAY=1;BYHOUR=0")
        first = next(iter(occurrences(rule, datetime(2026, 12, 20), limit=1)))
        self.assertEqual(first.year, 2027)
        self.assertLess(time.time() - started, 2.0)

    def test_an_impossible_secondly_rule_fails_fast(self):
        started = time.time()
        rule = parse_rule("FREQ=SECONDLY;BYMONTH=2;BYMONTHDAY=30")
        with self.assertRaises(RecurLimitError):
            next(iter(occurrences(rule, datetime(2026, 1, 1), limit=1)))
        self.assertLess(time.time() - started, 2.0)

    def test_a_year_9999_start_does_not_overflow(self):
        rule = parse_rule("FREQ=SECONDLY")
        values = list(occurrences(rule, datetime(9999, 12, 31, 23, 59, 58), limit=5))
        self.assertEqual(len(values), 2)


class Fuzz(unittest.TestCase):
    """Random text must never raise anything but RecurError."""

    ALPHABET = list("FREQ=DAILY;BYDAYMONTUWETHFRSSU,-+0123456789BYSETPOSWKST: \t\n") + [
        "\x00",
        "é",
        "🚀",
    ]

    def test_random_text_never_escapes_as_another_exception(self):
        rng = random.Random(20261220)
        for _ in range(3000):
            text = "".join(rng.choice(self.ALPHABET) for _ in range(rng.randint(0, 60)))
            try:
                rule = parse_rule(text)
            except RecurError:
                continue
            except Exception as exc:  # noqa: BLE001 - the whole point of the test
                self.fail("parse_rule raised %r for %r" % (exc, text))
            try:
                for value in occurrences(rule, datetime(2026, 1, 1), limit=2):
                    self.assertIsInstance(value, datetime)
            except RecurError:
                continue
            except Exception as exc:  # noqa: BLE001
                self.fail("occurrences raised %r for %r" % (exc, text))

    def test_random_mutations_of_a_valid_rule_never_escape(self):
        rng = random.Random(99)
        base = "FREQ=MONTHLY;INTERVAL=2;COUNT=5;BYDAY=1SU,-1SU;BYHOUR=9;BYMINUTE=0;WKST=SU"
        pieces = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789;=,-+:")
        for _ in range(1500):
            text = list(base)
            for _ in range(rng.randint(1, 6)):
                action = rng.random()
                index = rng.randrange(len(text)) if text else 0
                if action < 0.4 and text:
                    del text[index]
                elif action < 0.8:
                    text.insert(index, rng.choice(pieces))
                elif text:
                    text[index] = rng.choice(pieces)
            mutated = "".join(text)
            try:
                rule = parse_rule(mutated)
                for _value in occurrences(rule, datetime(2026, 1, 1), limit=2):
                    pass
            except RecurError:
                continue
            except Exception as exc:  # noqa: BLE001
                self.fail("raised %r for %r" % (exc, mutated))

    def test_random_start_values_never_escape(self):
        rng = random.Random(5)
        alphabet = list("0123456789TZ-:+ ")
        for _ in range(2000):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 20)))
            try:
                parse_dtstart(text)
            except RecurError:
                continue
            except Exception as exc:  # noqa: BLE001
                self.fail("parse_dtstart raised %r for %r" % (exc, text))


if __name__ == "__main__":
    unittest.main()
