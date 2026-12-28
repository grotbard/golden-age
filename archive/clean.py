"""Values that PostgreSQL can't keep. One of them must not stop the read of a whole table."""

import math
from datetime import datetime, timezone

NUL = "␀"


def clean(value: object) -> object:
    """The same value, or the nearest that PostgreSQL takes: a sign in place of a NUL or of half a
    character, and text in place of a number that isn't one."""
    if isinstance(value, str):
        return value.replace("\0", NUL).encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, list):
        return [clean(one) for one in value]
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    return value


def moment(value: str | None) -> datetime | None:
    """None too for what isn't a time, or is one that UTC has no year for. The row still has its text."""
    try:
        found = datetime.fromisoformat(value) if value else None
        return found and (found if found.tzinfo else found.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except (ValueError, OverflowError, TypeError):
        return None


def altered(row: dict) -> list[str]:
    """What of a row isn't kept as it came, for the report."""
    said = [f"{name} has a value that PostgreSQL can't keep, and has a sign in its place" for name, value in row.items() if clean(value) != value]
    if (day := row.get("LastUpdatedDate")) and moment(day) is None:
        said.append(f"LastUpdatedDate is {day!r}, which can't be used as a time")
    return said
