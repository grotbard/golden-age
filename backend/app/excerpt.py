"""The start of a law's official summary, for lists."""

import re
from textwrap import shorten

LENGTH = 160
_YEAR = re.compile(r",?\s*הת\S*\s*[-–]\s*\d{4}\.?\s*$")
_SAME_LAW_OTHER_YEAR = re.compile(r"[\s,]*ה?ת\S*[-–]\s*\d{4}")


def _end_of(name: str, text: str) -> int | None:
    """Where `name` ends in `text`, which must open with it. Only letters and
    digits count, since the feed varies dashes, quotes and spaces."""
    wanted = [c for c in name if c.isalnum()]
    found = 0
    for i, char in enumerate(text):
        if not char.isalnum():
            continue
        if char != wanted[found]:
            return None
        found += 1
        if found == len(wanted):
            following = text[i + 1 : i + 2]
            return None if following.isalnum() else i + 1
    return None


def _skip_title(title: str, summary: str) -> str | None:
    """The summary after an opening clause that only repeats the title."""
    text = summary.removeprefix("במסגרת ")
    end = _end_of(title, text)
    if end is None:
        end = _end_of(_YEAR.sub("", title), text)
        # The same name with another year is the law being amended.
        if end is None or _SAME_LAW_OTHER_YEAR.match(text, end):
            return None
    # "(hereinafter: the law)" belongs to the title.
    rest = re.sub(r"^\W*\(להלן[^)]*\)", "", text[end:])
    return rest.lstrip(" ,.)–-\n") or None


def official_excerpt(title: str, summary: str | None) -> str | None:
    """Official words only; an ellipsis marks each place they were cut."""
    if not summary:
        return None
    rest = _skip_title(title, summary)
    text = f"…{rest}" if rest else summary
    return shorten(text, LENGTH, placeholder="…")
