"""Which laws were passed for a limited time, and until when.

The feed doesn't say, so this list is made by reading the official summaries.
The import checks every entry against the stored summary and copies it to the
database. A search only finds the laws to read: it never sets a date.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Basis, Decision, DecisionSource, Repeal, Scope, Validity


@dataclass(frozen=True)
class KnownValidity:
    """What one law's official summary says about its end."""

    bill: int
    # "none": the law was read, and nothing in it ends.
    scope: Scope
    # `fingerprint()` of the summary that was read.
    summary: str
    # Only a date the summary states. One given as a duration is never worked out.
    valid_until: date | None = None
    # The words that show it. Without them, the title alone says it is temporary.
    quote: str | None = None
    # The earlier law whose end this one moved, and the words that name it.
    extends: int | None = None
    extends_quote: str | None = None
    # Why a person must decide, such as two dates that contradict each other.
    unclear: str | None = None
    # A role such as "site owner", never a name: this file is public.
    confirmed_by: str | None = None
    confirmed_on: date | None = None


KNOWN_VALIDITY: tuple[KnownValidity, ...] = ()


class InvalidValidity(Exception):
    """The list above doesn't fit the laws in the database."""


@dataclass
class ValidityResult:
    # What the database should hold, by decision id.
    rows: dict[int, dict] = field(default_factory=dict)
    # {bill id: why someone has to read it}
    to_read: dict[int, str] = field(default_factory=dict)

    @property
    def undated(self) -> int:
        """Temporary, with no date in the summary."""
        return sum(r["scope"] is not Scope.none and r["valid_until"] is None for r in self.rows.values())


def fingerprint(summary: str | None) -> str:
    return hashlib.sha256((summary or "").encode()).hexdigest()[:12]


MONTHS = (
    "ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
    "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר",
)
_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})([./])(\d{1,2})\2(\d{4}|\d{2})(?!\d)")
_WORDS = re.compile(rf"(?<!\d)(\d{{1,2}})\s+[בל]?({'|'.join(MONTHS)})\s+(\d{{4}})(?!\d)")
_YEAR_END = re.compile(r"(?:סוף|תום)\s+(?:ה?שנה\s+|שנת\s+)?(\d{4})(?!\d)")


def dates_in(text: str) -> set[date]:
    """Every calendar date written in the text, in the forms the summaries use."""
    found = [(y, m, d) for d, _, m, y in _NUMERIC.findall(text)]
    found += [(y, MONTHS.index(m) + 1, d) for d, m, y in _WORDS.findall(text)]
    found += [(y, 12, 31) for y in _YEAR_END.findall(text)]
    dates = set()
    for year, month, day in found:
        try:
            dates.add(date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day)))
        except ValueError:
            pass  # 31.2, or a number that only looks like a date
    return dates


_TEMPORARY = re.compile(r"הורא(?:ת|ות)\s+שעה")
_ENDS = re.compile(
    r"תוק[פף]|בתוקף|עומד(?:ת|ים|ות)? ב|תפקע|יפקע|פקע|יוארך|הוארכ?|מאריך|האריך|הארכ|תוארך|להאריך|לתקופה|עד"
)
_LENGTH = re.compile(r"(?:ל|למשך |בת |של )?(?:תקופה של )?\S+ (?:שנים|חודשים|ימים)|שנתיים|חודשיים")
NEAR = 80


def may_be_temporary(title: str, summary: str | None) -> bool:
    """Whether someone should read the summary for an end. Finds too much on purpose."""
    text = summary or ""
    if _TEMPORARY.search(title) or _TEMPORARY.search(text):
        return True
    return any(
        dates_in(around) or _LENGTH.search(around)
        for word in _ENDS.finditer(text)
        for around in [text[max(0, word.start() - NEAR) : word.end() + NEAR]]
    )


def _problem(entry: KnownValidity, law: Decision, changed: bool) -> str | None:
    """Why the entry can't be shown, or None."""
    summary = law.official_summary or ""
    if (entry.confirmed_by is None) != (entry.confirmed_on is None):
        return "a confirmation needs both a role and a day"
    if (entry.extends is None) != (entry.extends_quote is None):
        return "an extension needs both the law and the words that name it"
    if entry.scope is Scope.none:
        if entry.valid_until or entry.quote or entry.extends:
            return "nothing ends, yet it has a date, a quote or an extension"
        return None
    if entry.unclear and entry.valid_until:
        return "an unclear end can't have a date"
    if entry.quote is None:
        if entry.valid_until:
            return "a date needs a quote"
        return None if _TEMPORARY.search(law.title) else "no quote, and the title doesn't say it is temporary"
    for quote in filter(None, (entry.quote, entry.extends_quote)):
        if quote not in summary:
            return "the summary changed" if changed else f"not in the summary: {quote}"
    if entry.valid_until and entry.valid_until not in dates_in(entry.quote):
        return f"{entry.valid_until} is not in the quote: {entry.quote}"
    return None


async def check_validity(
    db: AsyncSession, known: Sequence[KnownValidity] | None = None
) -> ValidityResult:
    """Check the list against the stored laws. Only reads."""
    known = KNOWN_VALIDITY if known is None else known
    laws = {
        int(law.external_id): law
        for law in await db.scalars(
            select(Decision).where(Decision.source == DecisionSource.knesset_law)
        )
    }
    result = ValidityResult()
    errors = [f"bill {bill} is listed twice" for bill, n in Counter(e.bill for e in known).items() if n > 1]
    entries: dict[int, KnownValidity] = {}
    changed = set()
    for entry in known:
        law = laws.get(entry.bill)
        if law is None:
            errors.append(f"bill {entry.bill} is not stored")
            continue
        if differs := entry.summary != fingerprint(law.official_summary):
            changed.add(entry.bill)
            result.to_read[entry.bill] = "the summary changed"
        elif entry.unclear and not entry.confirmed_by:
            result.to_read[entry.bill] = entry.unclear
        problem = _problem(entry, law, differs)
        if problem is None:
            entries[entry.bill] = entry
        elif not differs:
            # A changed summary only waits to be read again; a wrong entry stops the import.
            errors.append(f"bill {entry.bill}: {problem}")
    listed = {e.bill for e in known}
    for bill, law in laws.items():
        if bill not in listed:
            if may_be_temporary(law.title, law.official_summary):
                result.to_read[bill] = "not read yet"

    repealed = set(await db.scalars(select(Repeal.decision_id)))
    # {earlier bill: the law that extended it}. With several, the last one published.
    later: dict[int, KnownValidity] = {}
    for entry in entries.values():
        if entry.extends is None:
            continue
        earlier = entries.get(entry.extends)
        if earlier is None or earlier.scope is Scope.none:
            if entry.extends not in changed:
                errors.append(f"bill {entry.bill} extends {entry.extends}, which is not listed as temporary")
        elif _order(laws[entry.bill]) <= _order(laws[entry.extends]):
            errors.append(f"bill {entry.bill} extends {entry.extends}, which is not an earlier law")
        elif entry.valid_until and earlier.valid_until and entry.valid_until <= earlier.valid_until:
            errors.append(f"bill {entry.bill} ends before bill {entry.extends}, which it extends")
        elif laws[entry.bill].id in repealed:
            result.to_read[entry.extends] = f"extended by bill {entry.bill}, which was repealed"
        elif entry.extends not in later or _order(laws[entry.bill]) > _order(laws[later[entry.extends].bill]):
            later[entry.extends] = entry
    if errors:
        raise InvalidValidity("app/validity.py: " + "; ".join(errors))

    for entry in entries.values():
        chain = [entry]
        # Every step goes to a later law, so this ends.
        while (following := later.get(chain[-1].bill)) is not None:
            chain.append(following)
        last = chain[-1]
        extended = last is not entry
        # The notice is confirmed only when a person confirmed all it says.
        confirmed = all(e.confirmed_by and e.bill not in changed for e in chain)
        result.rows[laws[entry.bill].id] = {
            "scope": entry.scope,
            "valid_until": entry.valid_until,
            "quote": entry.quote,
            "extended_by_id": laws[last.bill].id if extended else None,
            "extended_until": last.valid_until if extended else None,
            "basis": Basis.person if confirmed else Basis.ai,
            "confirmed_by": entry.confirmed_by if confirmed else None,
            "confirmed_on": entry.confirmed_on if confirmed else None,
        }
    return result


async def apply_validity(
    db: AsyncSession, known: Sequence[KnownValidity] | None = None
) -> ValidityResult:
    """Make the database say exactly what the list says. Runs after the repeals."""
    result = await check_validity(db, known)
    stored = {row.decision_id: row for row in await db.scalars(select(Validity))}
    for decision_id, fields in result.rows.items():
        row = stored.pop(decision_id, None)
        if row is None:
            row = Validity(decision_id=decision_id)
            db.add(row)
        for name, value in fields.items():
            setattr(row, name, value)
    for row in stored.values():
        await db.delete(row)
    await db.flush()
    return result


def _order(law: Decision) -> tuple[date, int]:
    published = law.published_at.date() if law.published_at else date.min
    return published, int(law.external_id)
