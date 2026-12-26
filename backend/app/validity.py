"""Which laws were passed for a limited time, and until when.

The feed doesn't say, so the list in `known_validity.py` is made by reading the
official summaries. The import checks every entry against the stored summary and
copies it to the database. A search only finds the laws to read: it never sets a date.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .known_validity import KNOWN_OUTCOMES, KNOWN_VALIDITY, KnownOutcome, KnownValidity
from .models import Basis, Decision, DecisionSource, Repeal, Scope, Step, Validity


class InvalidValidity(Exception):
    """The list doesn't fit the laws in the database."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("app/known_validity.py: " + "; ".join(problems))
        self.problems = list(problems)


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
_WORDS = re.compile(rf"(?<!\d)(\d{{1,2}})\s*[בל]?({'|'.join(MONTHS)})\s+(\d{{4}})(?!\d)")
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


# After these the arrangement is temporary again, with the later law's own end.
NEW_END = (Step.renewed, Step.replaced)
KNESSET_FILES = "https://fs.knesset.gov.il/"


def _problem(entry: KnownValidity, law: Decision, changed: bool) -> str | None:
    """Why the entry can't be shown, or None."""
    summary = law.official_summary or ""
    if (entry.confirmed_by is None) != (entry.confirmed_on is None):
        return "a confirmation needs both a role and a day"
    if any((e.bill is None) == (e.unlinked is None) for e in entry.extends):
        return "an extension needs either the earlier law or why it isn't linked"
    if entry.scope is Scope.none:
        if entry.valid_until or entry.quote or entry.extends:
            return "nothing ends, yet it has a date, a quote or an extension"
        return None
    if entry.law_url and not (entry.quote and entry.law_url.startswith(KNESSET_FILES)):
        return "an entry from the published law needs its quote and its address at the Knesset"
    if entry.summary_until and not (
        entry.law_url and entry.valid_until and entry.summary_until.year != entry.valid_until.year
        and (changed or entry.summary_until in dates_in(summary))
    ):
        return "`summary_until` is for a published law whose summary states another year"
    if entry.at_latest and not entry.valid_until:
        return "`at_latest` needs a date"
    if entry.quote is None:
        if entry.valid_until:
            return "a date needs a quote"
        if not _TEMPORARY.search(law.title):
            return "no quote, and the title doesn't say it is temporary"
    # Nobody but a reader can check a quote from the published law.
    quotes = [None if entry.law_url else entry.quote, *(e.quote for e in entry.extends)]
    for quote in filter(None, quotes):
        if quote not in summary:
            return "the summary changed" if changed else f"not in the summary: {quote}"
    dated = [(entry.valid_until, entry.quote), *((e.until, e.quote) for e in entry.extends)]
    for until, quote in dated:
        if until and until not in dates_in(quote):
            return f"{until} is not in the quote: {quote}"
    return None


async def check_validity(
    db: AsyncSession,
    known: Sequence[KnownValidity] | None = None,
    outcomes: Sequence[KnownOutcome] = (),
) -> ValidityResult:
    """Check the lists against the stored laws. Only reads."""
    if known is None:
        known, outcomes = KNOWN_VALIDITY, KNOWN_OUTCOMES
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
        elif entry.disputed and not entry.confirmed_by:
            result.to_read[entry.bill] = "the two readings differed"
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

    def follows(bill: int, earlier: int, verb: str) -> bool:
        """Whether the chain of the earlier law can go on to this one."""
        before = entries.get(earlier)
        if before is None or before.scope is Scope.none:
            if earlier not in changed:
                errors.append(f"bill {bill} {verb} {earlier}, which is not listed as temporary")
        elif len(before.extends) > 1:
            # Its end isn't one: following it could show another provision's date.
            errors.append(f"bill {bill} {verb} {earlier}, which extended several provisions")
        elif _order(laws[bill]) <= _order(laws[earlier]):
            errors.append(f"bill {bill} {verb} {earlier}, which is not an earlier law")
        else:
            return True
        return False

    # {earlier bill: the very next law and what it did}
    following: dict[int, tuple[int, Step]] = {}
    # {earlier bill: the law that extended it, and until when}. With several, the last one published.
    later: dict[int, tuple[KnownValidity, date | None]] = {}
    for entry in entries.values():
        for step in entry.extends:
            if step.bill is None:
                continue
            until = step.until or entry.valid_until
            if not follows(entry.bill, step.bill, "extends"):
                continue
            earlier = entries[step.bill]
            if until and earlier.valid_until and until <= earlier.valid_until:
                errors.append(f"bill {entry.bill} ends before bill {step.bill}, which it extends")
                continue
            if step.bill not in following or _order(laws[entry.bill]) > _order(laws[following[step.bill][0]]):
                following[step.bill] = entry.bill, Step.extended
            if laws[entry.bill].id in repealed:
                result.to_read[step.bill] = f"extended by bill {entry.bill}, which was repealed"
            elif step.bill not in later or _order(laws[entry.bill]) > _order(laws[later[step.bill][0].bill]):
                later[step.bill] = entry, until
    # {earlier bill: what came after the last extension}
    ends: dict[int, KnownOutcome] = {}
    for step in outcomes:
        name = f"bill {step.bill} after {step.earlier}"
        law, entry = laws.get(step.bill), entries.get(step.bill)
        if law is None:
            errors.append(f"bill {step.bill} is not stored")
            continue
        if not follows(step.bill, step.earlier, "follows"):
            continue
        if (step.confirmed_by is None) != (step.confirmed_on is None):
            errors.append(f"{name}: a confirmation needs both a role and a day")
        elif step.how is Step.extended or step.earlier in following:
            errors.append(f"{name}: an extension belongs in `extends`, and one law continues another")
        elif step.law_url and not step.law_url.startswith(KNESSET_FILES):
            errors.append(f"{name}: the published law needs its address at the Knesset")
        elif not step.law_url and step.bill not in listed:
            errors.append(f"{name}: a quote from a summary needs that law in the list")
        elif not step.law_url and step.quote not in (law.official_summary or ""):
            if step.bill not in changed:
                errors.append(f"{name}: not in the summary: {step.quote}")
        elif step.how in NEW_END and (entry is None or entry.scope is Scope.none):
            if step.bill not in changed:
                errors.append(f"{name}: the new arrangement is not listed as temporary")
        else:
            following[step.earlier] = step.bill, step.how
            if law.id in repealed:
                result.to_read[step.earlier] = f"followed by bill {step.bill}, which was repealed"
            else:
                ends[step.earlier] = step
    # The results count a chain by its last law, which only its own repeal can settle.
    for bill, (next_bill, _) in following.items():
        if laws[bill].id in repealed:
            result.to_read[bill] = f"repealed, yet bill {next_bill} came after it"
    if errors:
        raise InvalidValidity(errors)

    for entry in entries.values():
        chain, until = [entry], None
        # Every step goes to a later law, so this ends.
        while (extension := later.get(chain[-1].bill)) is not None:
            chain.append(extension[0])
            until = extension[1]
        extended = len(chain) > 1
        # The notice is confirmed only when a person confirmed all it says.
        said_by: list[KnownValidity | KnownOutcome] = [*chain]
        end, new = ends.get(chain[-1].bill), None
        if end:
            said_by.append(end)
            if end.how in NEW_END:
                new = entries[end.bill]
                said_by.append(new)
        confirmed = all(e.confirmed_by and e.bill not in changed for e in said_by)
        next_bill, next_step = following.get(entry.bill, (None, None))
        result.rows[laws[entry.bill].id] = {
            "scope": entry.scope,
            "valid_until": entry.valid_until,
            "at_latest": entry.at_latest,
            "quote": entry.quote,
            "law_url": entry.law_url,
            "summary_until": entry.summary_until,
            "extended_by_id": laws[chain[-1].bill].id if extended else None,
            "extended_until": until,
            "followed_by_id": laws[end.bill].id if end else None,
            "outcome": end.how if end else None,
            "followed_until": new.valid_until if new else None,
            "followed_at_latest": bool(new and new.at_latest),
            "next_id": laws[next_bill].id if next_bill else None,
            "next_step": next_step,
            "basis": Basis.person if confirmed else Basis.ai,
            "confirmed_by": entry.confirmed_by if confirmed else None,
            "confirmed_on": entry.confirmed_on if confirmed else None,
        }
    return result


async def apply_validity(
    db: AsyncSession,
    known: Sequence[KnownValidity] | None = None,
    outcomes: Sequence[KnownOutcome] = (),
) -> ValidityResult:
    """Make the database say exactly what the lists say. Runs after the repeals."""
    result = await check_validity(db, known, outcomes)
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
