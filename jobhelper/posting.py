"""One posting as a job board's API sent it, read field by field (#146).

A board answers with a list of postings. One posting in a shape the app cannot
read (not a record, no id, a title that is a number) is left out and counted;
before, it stopped the whole board or career site. The career sites
(scrapers_ats) and RemoteOK (scrapers_remote) read their postings here.
"""
from __future__ import annotations

import datetime
import math
from collections.abc import Callable
from typing import Any


class BadPosting(ValueError):
    """A posting, or a board's list of postings, the app cannot read."""


class Posting:
    """One posting as the board sent it. A field that is missing or empty reads as empty. The id and the text fields
    must be what the board promises: another type makes the whole posting unreadable (BadPosting). A date the app
    cannot read is only left empty: the posting is whole without it."""

    def __init__(self, raw: Any) -> None:
        if not isinstance(raw, dict):
            raise BadPosting("a posting that is not a record")
        self._raw = raw

    def ident(self, key: str = "id") -> str:
        """The posting's id, text or a whole number: a posting without one cannot be told from the others."""
        value = self._raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (str, int)) or value == "":
            raise BadPosting(key)
        return str(value)

    def text(self, *keys: str) -> str:
        """The first of these fields that holds something ("" when none does); it must be text."""
        for key in keys:
            value = self._raw.get(key)
            if value is None or value == "":
                continue
            if not isinstance(value, str):
                raise BadPosting(key)
            return value
        return ""

    def part(self, key: str) -> Posting:
        """A record inside the posting (a place, its categories); a missing one reads as empty."""
        return Posting(self._raw.get(key) or {})

    def day(self, *keys: str) -> str:
        """The first of these fields that holds an ISO date or time, as YYYY-MM-DD."""
        for key in keys:
            value = self._raw.get(key)
            if isinstance(value, str) and value:
                return value[:10]
        return ""

    def day_of_millis(self, key: str) -> str:
        """A date sent as milliseconds since 1970, as YYYY-MM-DD in UTC: the day the board means, wherever the app runs
        (the local time zone moved a posting made near midnight to the next or the day before)."""
        value = self._raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:     # none, or not a real date
            return ""
        try:
            return datetime.datetime.fromtimestamp(value / 1000, tz=datetime.timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):                # out of range, or not a number (NaN)
            return ""

    def amount(self, key: str) -> float:
        """A number such as a salary; 0 when the board sent none, words or no real number (NaN, infinity)."""
        value = self._raw.get(key)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else 0


def read_each(source: str, items: Any, make: Callable[[Posting], dict[str, Any]],
              left_out: Callable[[int], Any] | None = None) -> list[dict[str, Any]]:
    """Each posting of `source` made into a job by `make`. A posting it cannot read is left out, and the log says how
    many were; `left_out`, if given, is told the number too (a career site then counts as read only in part). An
    answer that is not a list, or one whose postings none can be read, is not what the app expects: BadPosting, and
    the whole source counts as not read, as before."""
    if not isinstance(items, (list, tuple)):
        raise BadPosting(f"{source} sent no list of postings")
    jobs: list[dict[str, Any]] = []
    for raw in items:
        try:
            jobs.append(make(Posting(raw)))
        except BadPosting:
            continue
    unread = len(items) - len(jobs)
    if unread and not jobs:
        raise BadPosting(f"{source}: none of its {unread} postings could be read")
    if unread:
        said = "1 posting could not be read and was" if unread == 1 else f"{unread} postings could not be read and were"
        print(f"  ! {source}: {said} left out")
        if left_out:
            left_out(unread)
    return jobs
