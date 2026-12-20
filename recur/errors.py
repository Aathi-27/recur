"""Errors raised by the recurrence engine.

Every failure the tool can report to a person is a ``RecurError``.  The
position fields let the CLI point at the exact characters that are wrong,
which is the difference between "invalid rule" and a message someone can act
on.

Hostile input is a first-class case here: the parser and the engine are
written so that *nothing* but ``RecurError`` (or its subclass
``RecurLimitError``) escapes on bad input.  ``tests/test_hostile.py`` fuzzes
that promise.
"""

from __future__ import annotations


class RecurError(ValueError):
    """A rule or start value that cannot be accepted.

    Parameters
    ----------
    message:
        One sentence, lower case, no trailing period, naming what is wrong.
    source:
        The text the error came from, used to draw the caret line.
    position:
        Zero-based offset into ``source`` where the problem starts.
    length:
        How many characters the problem spans (default 1).
    hint:
        Optional second sentence telling the reader how to fix it.
    """

    def __init__(self, message, source="", position=None, length=1, hint=None):
        super().__init__(message)
        self.message = message
        self.source = source
        self.position = position
        self.length = max(1, int(length or 1))
        self.hint = hint

    def render(self):
        """Return the error as the CLI prints it: message, source, caret."""
        lines = ["error: " + self.message]
        if self.source and self.position is not None:
            pos = max(0, min(self.position, len(self.source)))
            lines.append("  " + self.source)
            lines.append("  " + " " * pos + "^" * self.length)
        if self.hint:
            lines.append("hint: " + self.hint)
        return "\n".join(lines)

    def __str__(self):  # pragma: no cover - exercised through the CLI
        return self.render()


class RecurLimitError(RecurError):
    """The rule is valid but would cost more work than we agreed to spend.

    Raised instead of hanging.  A judge feeding ``FREQ=SECONDLY;COUNT=10**9``
    gets this message in milliseconds rather than a stuck terminal.
    """
