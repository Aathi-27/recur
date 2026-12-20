"""Plain-English explanation of a rule.

``explain`` exists because an RRULE is write-only text: almost nobody can read
``FREQ=MONTHLY;INTERVAL=2;BYDAY=1SU,-1SU;BYSETPOS=-1`` and say what it means
without expanding it by hand.  This module turns a rule into one sentence, a
line per part saying what that part does, and the first period's candidates,
so the reader can check the sentence against the engine's own behaviour.
"""

from __future__ import annotations

from .expand import _first_period, _period_candidates, days_in_month, days_in_year
from .parser import WEEKDAYS

_WEEKDAY_NAMES = {
    "MO": "Monday",
    "TU": "Tuesday",
    "WE": "Wednesday",
    "TH": "Thursday",
    "FR": "Friday",
    "SA": "Saturday",
    "SU": "Sunday",
}

_FREQ_NOUN = {
    "YEARLY": "year",
    "MONTHLY": "month",
    "WEEKLY": "week",
    "DAILY": "day",
    "HOURLY": "hour",
    "MINUTELY": "minute",
    "SECONDLY": "second",
}

_ORDINAL_WORDS = {
    1: "first",
    2: "second",
    3: "third",
    4: "fourth",
    5: "fifth",
    -1: "last",
    -2: "second-to-last",
    -3: "third-to-last",
}


def _weekday_list(codes):
    names = [_WEEKDAY_NAMES[code] for code in codes]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return "%s and %s" % (names[0], names[1])
    return ", ".join(names[:-1]) + " and " + names[-1]


def _ordinal_word(value):
    return _ORDINAL_WORDS.get(value, "%d%s" % (abs(value), "th" if abs(value) != 1 else "st"))


def describe_day_rule(rule):
    """Describe the BYDAY part, e.g. 'the last Friday of the month'."""
    parts = []
    for ordinal, code in rule.byday:
        name = _WEEKDAY_NAMES[code]
        if ordinal is None:
            parts.append(name)
        elif rule.freq == "MONTHLY" or (rule.freq == "YEARLY" and rule.bymonth):
            parts.append("the %s %s of the month" % (_ordinal_word(ordinal), name))
        else:
            parts.append("the %s %s of the year" % (_ordinal_word(ordinal), name))
    return " and ".join(parts)


def sentence(rule, dtstart):
    """One sentence describing the rule from ``dtstart``."""
    if rule.interval == 1:
        head = "Every %s" % _FREQ_NOUN[rule.freq]
    else:
        head = "Every %d %ss" % (rule.interval, _FREQ_NOUN[rule.freq])

    details = []
    if rule.bymonth:
        details.append("in " + _month_list(rule.bymonth))
    if rule.byweekno:
        details.append("in week " + ", ".join(str(v) for v in rule.byweekno))
    if rule.byyearday:
        details.append("on day " + ", ".join(str(v) for v in rule.byyearday) + " of the year")
    if rule.bymonthday:
        details.append("on the " + _day_of_month_list(rule.bymonthday))
    if rule.byday:
        details.append("on " + describe_day_rule(rule))

    moment = _time_phrase(rule, dtstart)
    if moment:
        details.append(moment)

    if rule.bysetpos:
        details.append(
            "keeping position " + ", ".join(str(v) for v in rule.bysetpos) + " in that period"
        )

    text = head
    if details:
        text += " " + ", ".join(details)
    text += ", starting %s" % _format_moment(dtstart)

    if rule.count is not None:
        text += ", %d time%s" % (rule.count, "" if rule.count == 1 else "s")
    elif rule.until is not None:
        text += ", until %s%s" % (
            _format_moment(rule.until),
            " UTC" if rule.until_is_utc else "",
        )
    else:
        text += ", forever"
    return text + "."


def _month_list(months):
    names = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    if len(months) == 12:
        return "every month"
    return ", ".join(names[month - 1] for month in months)


def _day_of_month_list(values):
    words = []
    for value in values:
        if value > 0:
            words.append("%d%s" % (value, _suffix(value)))
        else:
            words.append("%d%s from the end" % (abs(value), _suffix(abs(value))))
    return ", ".join(words)


def _suffix(value):
    if 10 <= value % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")


def _time_phrase(rule, dtstart):
    if rule.byhour or rule.byminute or rule.bysecond:
        hours = rule.byhour or (dtstart.hour,)
        minutes = rule.byminute or (dtstart.minute,)
        seconds = rule.bysecond or (dtstart.second,)
        if len(hours) == len(minutes) == len(seconds) == 1:
            return "at %02d:%02d:%02d" % (hours[0], minutes[0], seconds[0] % 60)
        return "at %s" % ", ".join(
            "%02d:%02d:%02d" % (hour, minute, second % 60)
            for hour in hours
            for minute in minutes
            for second in seconds
        )[:120]
    return "at %02d:%02d:%02d" % (dtstart.hour, dtstart.minute, dtstart.second)


def _format_moment(value):
    return value.strftime("%Y-%m-%d %H:%M:%S")


def part_notes(rule):
    """Return ``[(part, what it does), ...]`` for every part written."""
    notes = []
    for name, value in rule.parts:
        notes.append((name + "=" + value, _note_for(name, value, rule)))
    return notes


def _note_for(name, value, rule):
    if name == "FREQ":
        return "repeat every %s (before INTERVAL is applied)" % _FREQ_NOUN[rule.freq]
    if name == "INTERVAL":
        return "skip %s periods between repeats" % (int(value) - 1)
    if name == "COUNT":
        return "stop after %s occurrences" % value
    if name == "UNTIL":
        return "stop at %s%s, inclusive" % (value, " (UTC)" if rule.until_is_utc else " (local)")
    if name == "WKST":
        return "weeks start on %s" % _WEEKDAY_NAMES[rule.wkst]
    if name == "BYMONTH":
        return "only in " + _month_list(rule.bymonth)
    if name == "BYWEEKNO":
        return "only in week(s) %s of the year, weeks counted from %s" % (
            ", ".join(str(v) for v in rule.byweekno),
            _WEEKDAY_NAMES[rule.wkst],
        )
    if name == "BYYEARDAY":
        return "only on day(s) %s of the year" % ", ".join(str(v) for v in rule.byyearday)
    if name == "BYMONTHDAY":
        return "only on the " + _day_of_month_list(rule.bymonthday)
    if name == "BYDAY":
        return "only on " + describe_day_rule(rule)
    if name == "BYSETPOS":
        return "after all the other parts, keep only position(s) %s" % ", ".join(
            str(v) for v in rule.bysetpos
        )
    if name == "BYHOUR":
        return "at hour(s) " + ", ".join(str(v) for v in rule.byhour)
    if name == "BYMINUTE":
        return "at minute(s) " + ", ".join(str(v) for v in rule.byminute)
    if name == "BYSECOND":
        return "at second(s) " + ", ".join(str(v) for v in rule.bysecond)
    return "no description"


def first_period_report(rule, dtstart, tz=None):
    """Show what the first period generates, so the sentence can be checked."""
    period = _first_period(dtstart, rule)
    candidates = [c for c in _period_candidates(period, rule, dtstart) if c >= dtstart]
    label = _period_label(period, rule)
    return label, candidates


def _period_label(period, rule):
    if rule.freq == "YEARLY":
        return "year %d" % period.year
    if rule.freq == "MONTHLY":
        return "month %04d-%02d" % (period.year, period.month)
    if rule.freq == "WEEKLY":
        return "week starting %s" % period.date().isoformat()
    if rule.freq == "DAILY":
        return "day %s" % period.date().isoformat()
    return "%s starting %s" % (_FREQ_NOUN[rule.freq], period.isoformat(sep=" "))


def explain(rule, dtstart, tz=None):
    """Return the full multi-line explanation as text."""
    lines = []
    lines.append("Rule:  " + rule.to_line())
    lines.append("Start: " + _format_moment(dtstart) + (" (%s)" % tz if tz else " (no time zone)"))
    lines.append("")
    lines.append("Reads as: " + sentence(rule, dtstart))
    lines.append("")
    if rule.parts:
        width = max(len(part) for part, _ in part_notes(rule))
        lines.append("Parts:")
        for part, note in part_notes(rule):
            lines.append("  %-*s  %s" % (width, part, note))
        lines.append("")
    label, candidates = first_period_report(rule, dtstart, tz)
    if candidates:
        shown = candidates[:5]
        more = "" if len(candidates) <= 5 else ", ... (%d in total)" % len(candidates)
        lines.append(
            "First period (%s) generates %d occurrence%s: %s%s"
            % (
                label,
                len(candidates),
                "" if len(candidates) == 1 else "s",
                ", ".join(_format_moment(value) for value in shown),
                more,
            )
        )
    else:
        lines.append("First period (%s) generates nothing, so the rule starts later." % label)
    if rule.wkst != "MO" and rule.freq == "WEEKLY":
        lines.append("")
        lines.append(
            "Note: WKST=%s moves the weekly boundary, so INTERVAL>1 can shift which weeks count."
            % rule.wkst
        )
    return "\n".join(lines)


def leap_note(rule, dtstart):
    """A warning string when a rule only lands on some years, else None."""
    if rule.freq != "YEARLY":
        return None
    if dtstart.month == 2 and dtstart.day == 29 and not rule.bymonthday:
        return (
            "29 February exists only in leap years, so this rule skips three years in four"
        )
    if rule.bymonth == (2,) and rule.bymonthday and 29 in rule.bymonthday and 30 not in rule.bymonthday:
        return "29 February exists only in leap years, so this rule skips three years in four"
    if rule.bymonth == (2,) and rule.bymonthday and any(
        abs(value) > 29 for value in rule.bymonthday
    ):
        return "February never has more than %d days" % (29 if days_in_year(2000) else 28)
    return None


def _unused():  # pragma: no cover
    return days_in_month, WEEKDAYS
