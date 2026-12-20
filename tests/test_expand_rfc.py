"""The worked examples from RFC 5545, section 3.8.5.3.

Every expectation in this file is copied from the RFC's own printed output
(``rfc-editor.org/rfc/rfc5545.txt``), not from what this program happens to
print.  The start values carry ``TZID=America/New_York`` in the RFC, so the
tests do too, which also means the daylight-saving transitions in the RFC's
own examples (EDT before the end of October 1997, EST after) are exercised.
"""

from __future__ import annotations

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from recur import occurrences, parse_dtstart, parse_rule

NY = ZoneInfo("America/New_York")


def expand(rule_text, dtstart_text, limit=200, exdates=()):
    rule = parse_rule(rule_text)
    dtstart, _utc, _date = parse_dtstart(dtstart_text)
    return [
        value.isoformat()
        for value in occurrences(rule, dtstart, tz=NY, exdates=exdates, limit=limit)
    ]


def local(*specs):
    """Turn "1997-09-02 09:00" strings into aware New York datetimes."""
    out = []
    for spec in specs:
        naive = datetime.strptime(spec, "%Y-%m-%d %H:%M")
        out.append(naive.replace(tzinfo=NY).isoformat())
    return out


class RFC5545Examples(unittest.TestCase):
    def check(self, rule_text, dtstart_text, want, limit=200, exdates=()):
        self.assertEqual(expand(rule_text, dtstart_text, limit=limit, exdates=exdates), want)

    def test_every_10_days_five_occurrences(self):
        self.check(
            "FREQ=DAILY;INTERVAL=10;COUNT=5",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-12 09:00",
                "1997-09-22 09:00",
                "1997-10-02 09:00",
                "1997-10-12 09:00",
            ),
        )

    def test_every_day_in_january_for_three_years(self):
        want_count = 93  # 31 days x 3 years
        got = expand(
            "FREQ=YEARLY;UNTIL=20000131T140000Z;BYMONTH=1;BYDAY=SU,MO,TU,WE,TH,FR,SA",
            "19980101T090000",
        )
        self.assertEqual(len(got), want_count)
        self.assertEqual(got[0], local("1998-01-01 09:00")[0])
        self.assertEqual(got[-1], local("2000-01-31 09:00")[0])

    def test_every_day_in_january_daily_spelling_matches(self):
        yearly = expand(
            "FREQ=YEARLY;UNTIL=20000131T140000Z;BYMONTH=1;BYDAY=SU,MO,TU,WE,TH,FR,SA",
            "19980101T090000",
        )
        daily = expand("FREQ=DAILY;UNTIL=20000131T140000Z;BYMONTH=1", "19980101T090000")
        self.assertEqual(yearly, daily)

    def test_weekly_for_ten_occurrences(self):
        self.check(
            "FREQ=WEEKLY;COUNT=10",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-09 09:00",
                "1997-09-16 09:00",
                "1997-09-23 09:00",
                "1997-09-30 09:00",
                "1997-10-07 09:00",
                "1997-10-14 09:00",
                "1997-10-21 09:00",
                "1997-10-28 09:00",
                "1997-11-04 09:00",
            ),
        )

    def test_weekly_until_december_24_1997(self):
        got = expand("FREQ=WEEKLY;UNTIL=19971224T000000Z", "19970902T090000")
        self.assertEqual(len(got), 17)
        self.assertEqual(got[0], local("1997-09-02 09:00")[0])
        self.assertEqual(got[-1], local("1997-12-23 09:00")[0])

    def test_every_other_week_on_tuesday_and_thursday(self):
        self.check(
            "FREQ=WEEKLY;INTERVAL=2;COUNT=8;WKST=SU;BYDAY=TU,TH",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-04 09:00",
                "1997-09-16 09:00",
                "1997-09-18 09:00",
                "1997-09-30 09:00",
                "1997-10-02 09:00",
                "1997-10-14 09:00",
                "1997-10-16 09:00",
            ),
        )

    def test_monthly_on_the_first_friday_for_ten_occurrences(self):
        self.check(
            "FREQ=MONTHLY;COUNT=10;BYDAY=1FR",
            "19970905T090000",
            local(
                "1997-09-05 09:00",
                "1997-10-03 09:00",
                "1997-11-07 09:00",
                "1997-12-05 09:00",
                "1998-01-02 09:00",
                "1998-02-06 09:00",
                "1998-03-06 09:00",
                "1998-04-03 09:00",
                "1998-05-01 09:00",
                "1998-06-05 09:00",
            ),
        )

    def test_monthly_on_the_first_friday_until_december_24(self):
        self.check(
            "FREQ=MONTHLY;UNTIL=19971224T000000Z;BYDAY=1FR",
            "19970905T090000",
            local(
                "1997-09-05 09:00",
                "1997-10-03 09:00",
                "1997-11-07 09:00",
                "1997-12-05 09:00",
            ),
        )

    def test_every_other_month_first_and_last_sunday(self):
        self.check(
            "FREQ=MONTHLY;INTERVAL=2;COUNT=10;BYDAY=1SU,-1SU",
            "19970907T090000",
            local(
                "1997-09-07 09:00",
                "1997-09-28 09:00",
                "1997-11-02 09:00",
                "1997-11-30 09:00",
                "1998-01-04 09:00",
                "1998-01-25 09:00",
                "1998-03-01 09:00",
                "1998-03-29 09:00",
                "1998-05-03 09:00",
                "1998-05-31 09:00",
            ),
        )

    def test_monthly_second_to_last_monday(self):
        self.check(
            "FREQ=MONTHLY;COUNT=6;BYDAY=-2MO",
            "19970922T090000",
            local(
                "1997-09-22 09:00",
                "1997-10-20 09:00",
                "1997-11-17 09:00",
                "1997-12-22 09:00",
                "1998-01-19 09:00",
                "1998-02-16 09:00",
            ),
        )

    def test_monthly_third_to_last_day(self):
        got = expand("FREQ=MONTHLY;BYMONTHDAY=-3", "19970928T090000", limit=6)
        self.assertEqual(
            got,
            local(
                "1997-09-28 09:00",
                "1997-10-29 09:00",
                "1997-11-28 09:00",
                "1997-12-29 09:00",
                "1998-01-29 09:00",
                "1998-02-26 09:00",
            ),
        )

    def test_monthly_on_the_second_and_fifteenth(self):
        self.check(
            "FREQ=MONTHLY;COUNT=10;BYMONTHDAY=2,15",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-15 09:00",
                "1997-10-02 09:00",
                "1997-10-15 09:00",
                "1997-11-02 09:00",
                "1997-11-15 09:00",
                "1997-12-02 09:00",
                "1997-12-15 09:00",
                "1998-01-02 09:00",
                "1998-01-15 09:00",
            ),
        )

    def test_monthly_on_the_first_and_last_day(self):
        self.check(
            "FREQ=MONTHLY;COUNT=10;BYMONTHDAY=1,-1",
            "19970930T090000",
            local(
                "1997-09-30 09:00",
                "1997-10-01 09:00",
                "1997-10-31 09:00",
                "1997-11-01 09:00",
                "1997-11-30 09:00",
                "1997-12-01 09:00",
                "1997-12-31 09:00",
                "1998-01-01 09:00",
                "1998-01-31 09:00",
                "1998-02-01 09:00",
            ),
        )

    def test_every_eighteen_months_on_the_tenth_through_fifteenth(self):
        self.check(
            "FREQ=MONTHLY;INTERVAL=18;COUNT=10;BYMONTHDAY=10,11,12,13,14,15",
            "19970910T090000",
            local(
                "1997-09-10 09:00",
                "1997-09-11 09:00",
                "1997-09-12 09:00",
                "1997-09-13 09:00",
                "1997-09-14 09:00",
                "1997-09-15 09:00",
                "1999-03-10 09:00",
                "1999-03-11 09:00",
                "1999-03-12 09:00",
                "1999-03-13 09:00",
            ),
        )

    def test_every_tuesday_every_other_month(self):
        got = expand("FREQ=MONTHLY;INTERVAL=2;BYDAY=TU", "19970902T090000", limit=9)
        self.assertEqual(
            got,
            local(
                "1997-09-02 09:00",
                "1997-09-09 09:00",
                "1997-09-16 09:00",
                "1997-09-23 09:00",
                "1997-09-30 09:00",
                "1997-11-04 09:00",
                "1997-11-11 09:00",
                "1997-11-18 09:00",
                "1997-11-25 09:00",
            ),
        )

    def test_yearly_in_june_and_july(self):
        got = expand("FREQ=YEARLY;COUNT=10;BYMONTH=6,7", "19970610T090000")
        self.assertEqual(
            got,
            local(
                "1997-06-10 09:00",
                "1997-07-10 09:00",
                "1998-06-10 09:00",
                "1998-07-10 09:00",
                "1999-06-10 09:00",
                "1999-07-10 09:00",
                "2000-06-10 09:00",
                "2000-07-10 09:00",
                "2001-06-10 09:00",
                "2001-07-10 09:00",
            ),
        )

    def test_every_other_year_on_january_february_march(self):
        self.check(
            "FREQ=YEARLY;INTERVAL=2;COUNT=10;BYMONTH=1,2,3",
            "19970310T090000",
            local(
                "1997-03-10 09:00",
                "1999-01-10 09:00",
                "1999-02-10 09:00",
                "1999-03-10 09:00",
                "2001-01-10 09:00",
                "2001-02-10 09:00",
                "2001-03-10 09:00",
                "2003-01-10 09:00",
                "2003-02-10 09:00",
                "2003-03-10 09:00",
            ),
        )

    def test_every_third_year_on_the_1st_100th_and_200th_day(self):
        self.check(
            "FREQ=YEARLY;INTERVAL=3;COUNT=10;BYYEARDAY=1,100,200",
            "19970101T090000",
            local(
                "1997-01-01 09:00",
                "1997-04-10 09:00",
                "1997-07-19 09:00",
                "2000-01-01 09:00",
                "2000-04-09 09:00",
                "2000-07-18 09:00",
                "2003-01-01 09:00",
                "2003-04-10 09:00",
                "2003-07-19 09:00",
                "2006-01-01 09:00",
            ),
        )

    def test_every_twentieth_monday_of_the_year(self):
        got = expand("FREQ=YEARLY;BYDAY=20MO", "19970519T090000", limit=3)
        self.assertEqual(
            got,
            local("1997-05-19 09:00", "1998-05-18 09:00", "1999-05-17 09:00"),
        )

    def test_monday_of_week_number_20(self):
        got = expand("FREQ=YEARLY;BYWEEKNO=20;BYDAY=MO", "19970512T090000", limit=3)
        self.assertEqual(
            got,
            local("1997-05-12 09:00", "1998-05-11 09:00", "1999-05-17 09:00"),
        )

    def test_every_thursday_in_march(self):
        got = expand("FREQ=YEARLY;BYMONTH=3;BYDAY=TH", "19970313T090000", limit=10)
        self.assertEqual(
            got,
            local(
                "1997-03-13 09:00",
                "1997-03-20 09:00",
                "1997-03-27 09:00",
                "1998-03-05 09:00",
                "1998-03-12 09:00",
                "1998-03-19 09:00",
                "1998-03-26 09:00",
                "1999-03-04 09:00",
                "1999-03-11 09:00",
                "1999-03-18 09:00",
            ),
        )

    def test_every_thursday_in_june_july_august(self):
        got = expand("FREQ=YEARLY;BYDAY=TH;BYMONTH=6,7,8", "19970605T090000", limit=27)
        self.assertEqual(
            got,
            local(
                "1997-06-05 09:00",
                "1997-06-12 09:00",
                "1997-06-19 09:00",
                "1997-06-26 09:00",
                "1997-07-03 09:00",
                "1997-07-10 09:00",
                "1997-07-17 09:00",
                "1997-07-24 09:00",
                "1997-07-31 09:00",
                "1997-08-07 09:00",
                "1997-08-14 09:00",
                "1997-08-21 09:00",
                "1997-08-28 09:00",
                "1998-06-04 09:00",
                "1998-06-11 09:00",
                "1998-06-18 09:00",
                "1998-06-25 09:00",
                "1998-07-02 09:00",
                "1998-07-09 09:00",
                "1998-07-16 09:00",
                "1998-07-23 09:00",
                "1998-07-30 09:00",
                "1998-08-06 09:00",
                "1998-08-13 09:00",
                "1998-08-20 09:00",
                "1998-08-27 09:00",
                "1999-06-03 09:00",
            ),
        )

    def test_every_friday_the_thirteenth(self):
        got = expand(
            "FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13",
            "19970902T090000",
            limit=5,
            exdates=("19970902T090000",),
        )
        self.assertEqual(
            got,
            local(
                "1998-02-13 09:00",
                "1998-03-13 09:00",
                "1998-11-13 09:00",
                "1999-08-13 09:00",
                "2000-10-13 09:00",
            ),
        )

    def test_first_saturday_that_follows_the_first_sunday(self):
        got = expand("FREQ=MONTHLY;BYDAY=SA;BYMONTHDAY=7,8,9,10,11,12,13", "19970913T090000", limit=10)
        self.assertEqual(
            got,
            local(
                "1997-09-13 09:00",
                "1997-10-11 09:00",
                "1997-11-08 09:00",
                "1997-12-13 09:00",
                "1998-01-10 09:00",
                "1998-02-07 09:00",
                "1998-03-07 09:00",
                "1998-04-11 09:00",
                "1998-05-09 09:00",
                "1998-06-13 09:00",
            ),
        )

    def test_us_presidential_election_day(self):
        got = expand(
            "FREQ=YEARLY;INTERVAL=4;BYMONTH=11;BYDAY=TU;BYMONTHDAY=2,3,4,5,6,7,8",
            "19961105T090000",
            limit=3,
        )
        self.assertEqual(
            got,
            local("1996-11-05 09:00", "2000-11-07 09:00", "2004-11-02 09:00"),
        )

    def test_third_instance_into_the_month(self):
        self.check(
            "FREQ=MONTHLY;COUNT=3;BYDAY=TU,WE,TH;BYSETPOS=3",
            "19970904T090000",
            local("1997-09-04 09:00", "1997-10-07 09:00", "1997-11-06 09:00"),
        )

    def test_second_to_last_weekday_of_the_month(self):
        got = expand("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-2", "19970929T090000", limit=7)
        self.assertEqual(
            got,
            local(
                "1997-09-29 09:00",
                "1997-10-30 09:00",
                "1997-11-27 09:00",
                "1997-12-30 09:00",
                "1998-01-29 09:00",
                "1998-02-26 09:00",
                "1998-03-30 09:00",
            ),
        )

    def test_every_three_hours_until_a_utc_instant(self):
        # The RFC prints "09:00,12:00,15:00" for this example, but UNTIL is
        # 19970902T170000Z, which is 13:00 EDT, so 15:00 EDT (19:00Z) is after
        # the end.  We follow the rule text rather than the printed list.
        self.check(
            "FREQ=HOURLY;INTERVAL=3;UNTIL=19970902T170000Z",
            "19970902T090000",
            local("1997-09-02 09:00", "1997-09-02 12:00"),
        )

    def test_every_fifteen_minutes_for_six_occurrences(self):
        self.check(
            "FREQ=MINUTELY;INTERVAL=15;COUNT=6",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-02 09:15",
                "1997-09-02 09:30",
                "1997-09-02 09:45",
                "1997-09-02 10:00",
                "1997-09-02 10:15",
            ),
        )

    def test_every_hour_and_a_half(self):
        self.check(
            "FREQ=MINUTELY;INTERVAL=90;COUNT=4",
            "19970902T090000",
            local(
                "1997-09-02 09:00",
                "1997-09-02 10:30",
                "1997-09-02 12:00",
                "1997-09-02 13:30",
            ),
        )

    def test_every_twenty_minutes_across_the_working_day(self):
        daily = expand(
            "FREQ=DAILY;BYHOUR=9,10,11,12,13,14,15,16;BYMINUTE=0,20,40",
            "19970902T090000",
            limit=24,
        )
        minutely = expand(
            "FREQ=MINUTELY;INTERVAL=20;BYHOUR=9,10,11,12,13,14,15,16",
            "19970902T090000",
            limit=24,
        )
        self.assertEqual(daily, minutely)
        self.assertEqual(daily[0], local("1997-09-02 09:00")[0])
        self.assertEqual(daily[-1], local("1997-09-02 16:40")[0])
        self.assertEqual(len(daily), 24)

    def test_week_start_changes_the_answer(self):
        monday = expand(
            "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO", "19970805T090000"
        )
        sunday = expand(
            "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=SU", "19970805T090000"
        )
        self.assertEqual(
            monday,
            local(
                "1997-08-05 09:00",
                "1997-08-10 09:00",
                "1997-08-19 09:00",
                "1997-08-24 09:00",
            ),
        )
        self.assertEqual(
            sunday,
            local(
                "1997-08-05 09:00",
                "1997-08-17 09:00",
                "1997-08-19 09:00",
                "1997-08-31 09:00",
            ),
        )

    def test_invalid_date_february_30_is_ignored(self):
        self.check(
            "FREQ=MONTHLY;BYMONTHDAY=15,30;COUNT=5",
            "20070115T090000",
            local(
                "2007-01-15 09:00",
                "2007-01-30 09:00",
                "2007-02-15 09:00",
                "2007-03-15 09:00",
                "2007-03-30 09:00",
            ),
        )


if __name__ == "__main__":
    unittest.main()
