"""Strict parser for RFC 5545 RECUR values and iCalendar DATE-TIME starts.

The parser does three jobs, in this order:

1. Split the text into parts and keep every part's offset, so errors can point
   at the exact characters that are wrong.
2. Turn each value into a typed field (ints, weekday tuples, datetimes).
3. Enforce the RFC's *structural* rules, which are about which parts may be
   combined, not about what they mean.  The meaning is ``expand.py``'s job.

The structural rules enforced here (RFC 5545 section 3.3.10):

* ``FREQ`` is required and must be one of the seven frequencies.
* ``COUNT`` and ``UNTIL`` must not both appear.
* ``UNTIL`` must be a DATE or DATE-TIME, with ``Z`` when it is UTC.
* ``BYWEEKNO`` is only valid with ``FREQ=YEARLY``.
* ``BYYEARDAY`` is not valid with ``FREQ=DAILY``, ``WEEKLY`` or ``MONTHLY``.
* ``BYMONTHDAY`` is not valid with ``FREQ=WEEKLY``.
* A numeric ``BYDAY`` (``1MO``, ``-1FR``) is only valid with ``MONTHLY`` or
  ``YEARLY``, and never together with ``BYWEEKNO``.
* ``BYSETPOS`` needs at least one other ``BY*`` part to select from.
* Every value is range-checked; zero is never a legal ordinal or month day.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, date

from .errors import RecurError

WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
FREQS = ("SECONDLY", "MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY")

# name -> (min, max) for the parts that hold a plain integer list
_INT_RANGES = {
    "BYSECOND": (0, 60),
    "BYMINUTE": (0, 59),
    "BYHOUR": (0, 23),
    "BYMONTHDAY": (-31, 31),
    "BYYEARDAY": (-366, 366),
    "BYWEEKNO": (-53, 53),
    "BYMONTH": (1, 12),
    "BYSETPOS": (-366, 366),
}

# Parts where 0 is meaningless: there is no 0th day of a month, no week 0 and
# no 0th position.  (BYSECOND, BYMINUTE and BYHOUR do accept 0.)
_NO_ZERO = {"BYMONTHDAY", "BYYEARDAY", "BYWEEKNO", "BYSETPOS"}

_BYDAY_RE = re.compile(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$")
_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_DATETIME_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z)?$")
# Shorthand people actually type: 20260101T0900 (no seconds).
_DATETIME_SHORT_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(Z)?$")
_ISO_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:?\d{2})?)?$"
)


@dataclass(frozen=True)
class Rule:
    """A parsed, structurally valid recurrence rule."""

    freq: str
    interval: int = 1
    count: int | None = None
    until: datetime | None = None
    until_is_utc: bool = False
    bysecond: tuple = ()
    byminute: tuple = ()
    byhour: tuple = ()
    byday: tuple = ()          # ((ordinal or None, "MO"), ...)
    bymonthday: tuple = ()
    byyearday: tuple = ()
    byweekno: tuple = ()
    bymonth: tuple = ()
    bysetpos: tuple = ()
    wkst: str = "MO"
    source: str = ""
    parts: tuple = ()          # ((name, value), ...) in the order written

    # -- small helpers the engine and the explainer share -------------------
    @property
    def wkst_index(self):
        return WEEKDAYS.index(self.wkst)

    def byday_codes(self):
        """Weekday indexes (Mon=0) named by BYDAY, ignoring any ordinal."""
        return {WEEKDAYS.index(code) for _, code in self.byday}

    def has_by_part(self):
        return any(
            (
                self.bysecond,
                self.byminute,
                self.byhour,
                self.byday,
                self.bymonthday,
                self.byyearday,
                self.byweekno,
                self.bymonth,
            )
        )

    def to_line(self):
        """Re-render the rule as a normalised ``RRULE:`` line."""
        bits = ["FREQ=" + self.freq]
        if self.interval != 1:
            bits.append("INTERVAL=%d" % self.interval)
        if self.count is not None:
            bits.append("COUNT=%d" % self.count)
        if self.until is not None:
            bits.append("UNTIL=" + _format_until(self.until, self.until_is_utc))
        for name in ("bysecond", "byminute", "byhour"):
            values = getattr(self, name)
            if values:
                bits.append("%s=%s" % (name.upper(), ",".join(str(v) for v in values)))
        if self.byday:
            bits.append(
                "BYDAY="
                + ",".join(
                    ("" if ordinal is None else str(ordinal)) + code
                    for ordinal, code in self.byday
                )
            )
        for name in ("bymonthday", "byyearday", "byweekno", "bymonth", "bysetpos"):
            values = getattr(self, name)
            if values:
                bits.append("%s=%s" % (name.upper(), ",".join(str(v) for v in values)))
        if self.wkst != "MO":
            bits.append("WKST=" + self.wkst)
        return "RRULE:" + ";".join(bits)


def _format_until(value, is_utc):
    text = value.strftime("%Y%m%dT%H%M%S")
    return text + "Z" if is_utc else text


# ---------------------------------------------------------------------------
# rule parsing
# ---------------------------------------------------------------------------


def parse_rule(text):
    """Parse ``FREQ=...;...`` (optionally prefixed with ``RRULE:``).

    Raises ``RecurError`` with a caret position for anything unacceptable.
    """
    if text is None:
        raise RecurError("no rule given", "", 0, 1, "pass a rule such as FREQ=WEEKLY;BYDAY=MO")
    if not isinstance(text, str):
        raise RecurError("rule must be text, not %s" % type(text).__name__, "", 0, 1)
    source = text
    stripped = text.strip()
    if not stripped:
        raise RecurError("the rule is empty", source, 0, 1, "pass a rule such as FREQ=DAILY")

    # Allow a leading RRULE: / RRULE;PARAM=...: prefix and remember where the
    # value starts so caret positions still line up with the original text.
    offset = text.index(stripped[0]) if stripped[0] in text else 0
    body = stripped
    prefix = re.match(r"(?i)^RRULE(;[^:]*)?:", body)
    if prefix:
        offset += prefix.end()
        body = body[prefix.end():]
    elif body.upper().startswith("RRULE") and "=" not in body.split(":")[0]:
        raise RecurError(
            "RRULE must be followed by a colon",
            source,
            offset + 5,
            1,
            "write RRULE:FREQ=...",
        )

    parts = []
    cursor = offset
    for chunk in _split_with_offsets(body, offset, ";"):
        chunk_text, chunk_pos = chunk
        if not chunk_text.strip():
            raise RecurError("empty part between semicolons", source, chunk_pos, 1)
        if "=" not in chunk_text:
            raise RecurError(
                "part %r has no '='" % chunk_text,
                source,
                chunk_pos,
                len(chunk_text),
                "each part looks like NAME=VALUE",
            )
        name, _, value = chunk_text.partition("=")
        name_pos = chunk_pos
        value_pos = chunk_pos + len(name) + 1
        name = name.strip().upper()
        if name != chunk_text.partition("=")[0].strip().upper():  # pragma: no cover
            pass
        if not name:
            raise RecurError("part is missing its name", source, chunk_pos, 1)
        if not value.strip():
            raise RecurError(
                "%s has no value" % name, source, value_pos, max(1, len(chunk_text) - len(name) - 1)
            )
        parts.append((name, value.strip(), name_pos, value_pos))
        cursor = chunk_pos + len(chunk_text) + 1

    seen = {}
    for name, value, name_pos, value_pos in parts:
        if name in seen:
            raise RecurError(
                "%s is given twice" % name,
                source,
                name_pos,
                len(name),
                "keep one %s" % name,
            )
        seen[name] = value

    known = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "WKST"} | set(_INT_RANGES) | {"BYDAY"}
    for name, value, name_pos, value_pos in parts:
        if name not in known:
            raise RecurError(
                "unknown part %s" % name,
                source,
                name_pos,
                len(name),
                "known parts: " + ", ".join(sorted(known)),
            )

    if "FREQ" not in seen:
        raise RecurError(
            "FREQ is required",
            source,
            offset,
            max(1, len(body.split(";")[0])),
            "start the rule with FREQ=WEEKLY, FREQ=DAILY, ...",
        )

    freq = seen["FREQ"].upper()
    if freq not in FREQS:
        pos = _value_pos(parts, "FREQ")
        raise RecurError(
            "FREQ=%s is not a frequency" % seen["FREQ"],
            source,
            pos,
            len(seen["FREQ"]),
            "use one of " + ", ".join(FREQS),
        )

    interval = _parse_positive(seen.get("INTERVAL"), "INTERVAL", source, parts, default=1)
    count = None
    if "COUNT" in seen:
        count = _parse_positive(seen["COUNT"], "COUNT", source, parts)
        if count == 0:
            raise RecurError("COUNT must be at least 1", source, _value_pos(parts, "COUNT"), 1)

    if "COUNT" in seen and "UNTIL" in seen:
        raise RecurError(
            "COUNT and UNTIL cannot both be set",
            source,
            _name_pos(parts, "UNTIL"),
            len("UNTIL"),
            "use COUNT for a number of occurrences, or UNTIL for an end time",
        )

    until = None
    until_is_utc = False
    if "UNTIL" in seen:
        until, until_is_utc = _parse_until(
            seen["UNTIL"], source, _value_pos(parts, "UNTIL")
        )

    wkst = seen.get("WKST", "MO").upper()
    if wkst not in WEEKDAYS:
        raise RecurError(
            "WKST=%s is not a weekday" % seen["WKST"],
            source,
            _value_pos(parts, "WKST"),
            len(seen["WKST"]),
            "use one of " + ", ".join(WEEKDAYS),
        )

    values = {}
    for name, (low, high) in _INT_RANGES.items():
        if name not in seen:
            values[name] = ()
            continue
        values[name] = _parse_int_list(
            seen[name], name, low, high, source, _value_pos(parts, name)
        )

    byday = ()
    if "BYDAY" in seen:
        byday = _parse_byday(seen["BYDAY"], source, _value_pos(parts, "BYDAY"))

    _check_combinations(
        freq, byday, values, seen, source, parts, wkst
    )

    return Rule(
        freq=freq,
        interval=interval,
        count=count,
        until=until,
        until_is_utc=until_is_utc,
        bysecond=values["BYSECOND"],
        byminute=values["BYMINUTE"],
        byhour=values["BYHOUR"],
        byday=byday,
        bymonthday=values["BYMONTHDAY"],
        byyearday=values["BYYEARDAY"],
        byweekno=values["BYWEEKNO"],
        bymonth=values["BYMONTH"],
        bysetpos=values["BYSETPOS"],
        wkst=wkst,
        source=source,
        parts=tuple((name, value) for name, value, _, _ in parts),
    )


def _split_with_offsets(text, base, sep):
    out = []
    start = 0
    for i, char in enumerate(text):
        if char == sep:
            out.append((text[start:i], base + start))
            start = i + 1
    out.append((text[start:], base + start))
    return out


def _name_pos(parts, name):
    for part_name, _, name_pos, _ in parts:
        if part_name == name:
            return name_pos
    return 0


def _value_pos(parts, name):
    for part_name, _, _, value_pos in parts:
        if part_name == name:
            return value_pos
    return 0


def _parse_positive(raw, name, source, parts, default=None):
    if raw is None:
        return default
    try:
        value = int(raw, 10)
    except ValueError:
        raise RecurError(
            "%s=%s is not a whole number" % (name, raw),
            source,
            _value_pos(parts, name),
            len(raw),
        ) from None
    if value < 1:
        raise RecurError(
            "%s must be at least 1" % name,
            source,
            _value_pos(parts, name),
            len(raw),
        )
    if value > 10 ** 6:
        raise RecurError(
            "%s is larger than this tool accepts (1,000,000)" % name,
            source,
            _value_pos(parts, name),
            len(raw),
        )
    return value


def _parse_int_list(raw, name, low, high, source, base_pos):
    out = []
    offset = 0
    for token in raw.split(","):
        text = token.strip()
        pos = base_pos + offset
        offset += len(token) + 1
        if not text:
            raise RecurError(
                "%s has an empty value in its list" % name, source, pos, 1
            )
        try:
            value = int(text, 10)
        except ValueError:
            raise RecurError(
                "%s=%s is not a whole number" % (name, text), source, pos, len(text)
            ) from None
        if value == 0 and name in _NO_ZERO:
            raise RecurError(
                "%s=0 is not a legal value" % name,
                source,
                pos,
                len(text),
                "count from 1, or from the end with a negative number such as -1",
            )
        if value < low or value > high:
            raise RecurError(
                "%s=%d is out of range %d..%d" % (name, value, low, high),
                source,
                pos,
                len(text),
                "zero is never a legal value here",
            )
        if value not in out:
            out.append(value)
    return tuple(out)


def _parse_byday(raw, source, base_pos):
    out = []
    offset = 0
    for token in raw.split(","):
        text = token.strip().upper()
        pos = base_pos + offset
        offset += len(token) + 1
        if not text:
            raise RecurError("BYDAY has an empty value in its list", source, pos, 1)
        match = _BYDAY_RE.match(text)
        if not match:
            raise RecurError(
                "BYDAY=%s is not a weekday" % text,
                source,
                pos,
                len(text),
                "use MO, TU, WE, TH, FR, SA, SU, optionally with an ordinal such as 1MO or -1FR",
            )
        ordinal = int(match.group(1)) if match.group(1) else None
        if ordinal == 0:
            raise RecurError(
                "BYDAY=%s has ordinal 0" % text,
                source,
                pos,
                len(text),
                "the first Monday is 1MO and the last is -1MO",
            )
        if ordinal is not None and abs(ordinal) > 53:
            raise RecurError(
                "BYDAY=%s has an ordinal outside 1..53" % text, source, pos, len(text)
            )
        entry = (ordinal, match.group(2))
        if entry not in out:
            out.append(entry)
    return tuple(out)


def _parse_until(raw, source, pos):
    text = raw.strip()
    is_utc = text.endswith("Z")
    core = text[:-1] if is_utc else text
    try:
        if _DATE_RE.match(core):
            return datetime.strptime(core, "%Y%m%d"), is_utc
        if _DATETIME_RE.match(core):
            return datetime.strptime(core, "%Y%m%dT%H%M%S"), is_utc
        if _DATETIME_SHORT_RE.match(core):
            return datetime.strptime(core, "%Y%m%dT%H%M"), is_utc
        iso = _parse_iso_datetime(core)
        if iso is not None:
            return iso, is_utc
    except ValueError:
        pass
    raise RecurError(
        "UNTIL=%s is not a date or date-time" % raw,
        source,
        pos,
        len(raw),
        "write UNTIL=20261231T235959Z, or UNTIL=20261231 for a whole day",
    )


def _check_combinations(freq, byday, values, seen, source, parts, wkst):
    def fail(name, message, hint=None):
        raise RecurError(message, source, _name_pos(parts, name), len(name), hint)

    if values["BYWEEKNO"] and freq != "YEARLY":
        fail("BYWEEKNO", "BYWEEKNO is only valid with FREQ=YEARLY")
    if values["BYYEARDAY"] and freq in ("DAILY", "WEEKLY", "MONTHLY"):
        fail(
            "BYYEARDAY",
            "BYYEARDAY cannot be used with FREQ=%s" % freq,
            "BYYEARDAY belongs to FREQ=YEARLY",
        )
    if values["BYMONTHDAY"] and freq == "WEEKLY":
        fail(
            "BYMONTHDAY",
            "BYMONTHDAY cannot be used with FREQ=WEEKLY",
            "a weekly rule selects days with BYDAY",
        )
    if byday and freq not in ("MONTHLY", "YEARLY") and any(o is not None for o, _ in byday):
        fail(
            "BYDAY",
            "a numbered BYDAY (1MO, -1FR) needs FREQ=MONTHLY or FREQ=YEARLY",
            "with FREQ=%s use plain weekdays such as BYDAY=MO,TH" % freq,
        )
    if byday and values["BYWEEKNO"] and any(o is not None for o, _ in byday):
        fail("BYDAY", "a numbered BYDAY cannot be combined with BYWEEKNO")
    if values["BYSETPOS"] and not (
        values["BYSECOND"]
        or values["BYMINUTE"]
        or values["BYHOUR"]
        or byday
        or values["BYMONTHDAY"]
        or values["BYYEARDAY"]
        or values["BYWEEKNO"]
        or values["BYMONTH"]
    ):
        fail(
            "BYSETPOS",
            "BYSETPOS needs another BY part to select from",
            "for example BYDAY=MO,TU,WE;BYSETPOS=-1",
        )


# ---------------------------------------------------------------------------
# DTSTART parsing
# ---------------------------------------------------------------------------


def parse_dtstart(text):
    """Parse a start value into ``(naive datetime, is_utc, is_date)``.

    Accepts iCalendar (``20261218T180000``), iCalendar UTC
    (``20261218T180000Z``), date only (``20261218``) and ISO 8601
    (``2026-12-18T18:00``, ``2026-12-18``).
    """
    if text is None:
        raise RecurError("no DTSTART given", "", 0, 1, "pass --dtstart 20261218T180000")
    if isinstance(text, datetime):
        return text.replace(tzinfo=None), False, False
    if isinstance(text, date):
        return datetime(text.year, text.month, text.day), False, True
    if not isinstance(text, str):
        raise RecurError("DTSTART must be text", "", 0, 1)
    raw = text.strip()
    if not raw:
        raise RecurError("DTSTART is empty", text, 0, 1)
    is_utc = raw.endswith("Z")
    core = raw[:-1] if is_utc else raw
    try:
        if _DATE_RE.match(core):
            return datetime.strptime(core, "%Y%m%d"), is_utc, True
        if _DATETIME_RE.match(core):
            return datetime.strptime(core, "%Y%m%dT%H%M%S"), is_utc, False
        if _DATETIME_SHORT_RE.match(core):
            return datetime.strptime(core, "%Y%m%dT%H%M"), is_utc, False
    except ValueError as exc:
        raise RecurError(
            "DTSTART=%s is not a real date (%s)" % (raw, exc), text, 0, len(raw)
        ) from None
    iso = _parse_iso_datetime(core)
    if iso is not None:
        return iso, is_utc, len(core) == 10
    raise RecurError(
        "DTSTART=%s is not a date or date-time" % raw,
        text,
        0,
        len(raw),
        "write 20261218T180000, 20261218, 2026-12-18T18:00 or 2026-12-18",
    )


def _parse_iso_datetime(core):
    match = _ISO_RE.match(core)
    if not match:
        return None
    year, month, day = (int(match.group(i)) for i in (1, 2, 3))
    hour = int(match.group(4) or 0)
    minute = int(match.group(5) or 0)
    second = int(match.group(6) or 0)
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError as exc:
        raise RecurError("not a real date-time: %s" % exc, core, 0, len(core)) from None
