"""recur - an RFC 5545 recurrence engine with tests that try to break it.

Quick start::

    from recur import parse_rule, parse_dtstart, occurrences

    rule = parse_rule("FREQ=MONTHLY;BYDAY=-1FR")
    dtstart, _utc, _date = parse_dtstart("20260101T090000")
    for value in occurrences(rule, dtstart, limit=3):
        print(value.isoformat())
"""

from .errors import RecurError, RecurLimitError
from .expand import occurrences, occurrences_after, to_aware
from .explain import explain
from .parser import Rule, parse_dtstart, parse_rule

__all__ = [
    "RecurError",
    "RecurLimitError",
    "Rule",
    "explain",
    "occurrences",
    "occurrences_after",
    "parse_dtstart",
    "parse_rule",
    "to_aware",
]

__version__ = "1.0.0"
