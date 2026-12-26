"""The numbers of the trends page.

Every number is a set of laws, defined once here. The chart shows the size of
the set and its list shows the set itself, so the two can't differ.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .bills import PRIVATE_NAME
from .known_validity import KNOWN_VALIDITY, KnownValidity
from .models import (
    BillCounts, Decision, DecisionSource, FinalVote, KnessetSession, Scope, Validity, VoteMethod, VoteRecord,
)
from .schemas import Bar, Chart, ListLink, Measure, Month, Period, Sentence, TrendsOut
from .validity import MONTHS, fingerprint
from .votes import SEATS, israeli_day

DAY = timedelta(days=1)
# The Knesset the page describes. A later one joins the pace chart after this
# many full months; until then it is one sentence.
TERM = 25
FULL_MONTHS = 6
RUSH_DAYS = 14
# A rush: at least this many times the laws an even pace would give those days.
RUSH_TIMES = 2


@dataclass
class Law:
    id: int
    term: int
    title: str
    initiative: str | None
    committee: str | None
    # The Israeli day of the final vote.
    day: date | None
    # Members recorded in it; null when it was not recorded by name.
    recorded: int | None
    summarised: bool
    # What of it was set for a limited time. Null: nobody read it for that.
    scope: Scope | None
    # What was read about its end.
    entry: KnownValidity | None


@dataclass
class Data:
    as_of: date
    laws: list[Law]
    sessions: list[KnessetSession]  # in order of time
    counts: BillCounts | None

    def of(self, term: int) -> list[Law]:
        return [law for law in self.laws if law.term == term]

    def starts(self) -> dict[int, date]:
        """The first day of each Knesset."""
        first: dict[int, date] = {}
        for session in self.sessions:
            first.setdefault(session.term, session.start_date)
        return first


def _ids(laws: Iterable[Law]) -> list[int]:
    return [law.id for law in sorted(laws, key=lambda l: (l.day or date.min, l.id), reverse=True)]


def _laws(count: int) -> str:
    return "חוק אחד" if count == 1 else f"{count:,} חוקים"


def _percent(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%"


def _day(day: date) -> str:
    return f"{day.day} ב{MONTHS[day.month - 1]} {day.year}"


def _month_name(first: date) -> str:
    return f"{MONTHS[first.month - 1]} {first.year}"


def _next_month(first: date) -> date:
    return (first + 31 * DAY).replace(day=1)


def _link(measure: Measure, text: str | None = None) -> ListLink:
    return ListLink(list=measure.key, text=text or _laws(measure.count))


def _period(data: Data) -> str:
    starts = data.starts()
    later = [start for term, start in starts.items() if term > TERM]
    return f"הכנסת ה־{TERM}, {_day(starts[TERM])} עד {_day(min([s - DAY for s in later] + [data.as_of]))}."


def _no_vote(laws: list[Law]) -> tuple[list[Sentence], list[Measure]]:
    """The laws a chart about votes can't count, said below it."""
    missing = Measure(key="no-vote", label="אין הצבעה סופית במאגר",
                      list_title="חוקים שאין להם הצבעה סופית במאגר של הכנסת",
                      laws=_ids(law for law in laws if law.day is None))
    if not missing.count:
        return [], []
    return [["לא נספרו כאן ", _link(missing), " שאין להם הצבעה סופית במאגר."]], [missing]


# --- 1. How many members decided -------------------------------------------

def decided(data: Data) -> Chart | None:
    laws = data.of(TERM)
    named = [law for law in laws if law.recorded is not None]
    if not named:
        return None
    bars = []
    for low in range(1, SEATS, 10):
        group = [law for law in named if low <= law.recorded < low + 10]
        bars.append(Bar(
            key=f"{low}-{low + 9}", label=f"{low} עד {low + 9}", laws=_ids(group),
            list_title=f"חוקים שבהצבעה הסופית עליהם נרשמו {low} עד {low + 9} חברי כנסת",
            remark=_percent(len(group), len(named)), highlight=low == 1,
        ))
    every = Measure(key="recorded", label="הצבעות שנרשמו בשמות", laws=_ids(named),
                    list_title="חוקים שההצבעה הסופית עליהם נרשמה בשמות")
    hands = Measure(key="show-of-hands", label="הרמת ידיים",
                    list_title="חוקים שעברו בהרמת ידיים, בלי רישום שמות",
                    laws=_ids(law for law in laws if law.day and law.recorded is None))
    notes, lists = _no_vote(laws)
    if hands.count:
        notes.insert(0, ["לא נספרו כאן ", _link(hands), " שעברו בהרמת ידיים, בלי רישום שמות."])
        lists.append(hands)
    return Chart(
        key="decided",
        title=f"{bars[0].count} מתוך {len(named)} חוקים עברו בהצבעה סופית שנרשמו בה 10 חברי כנסת לכל היותר",
        definition=["כמה חברי כנסת נרשמו בהצבעה הסופית על כל חוק: בעד, נגד, נמנעו או נכחו בלי להצביע. ",
                    "נספרו ", _link(every), " שההצבעה עליהם נרשמה בשמות."],
        period=_period(data), bars=bars, notes=notes, lists=[every, *lists],
    )


# --- 2. Pace ----------------------------------------------------------------

def _months(start: date, end: date) -> list[date]:
    months, month = [], start.replace(day=1)
    while month <= end:
        months.append(month)
        month = _next_month(month)
    return months


def _ready(start: date, as_of: date) -> bool:
    """Whether a Knesset that began then has enough full months to be drawn."""
    full = [m for m in _months(start, as_of) if m >= start and _next_month(m) - DAY <= as_of]
    return len(full) >= FULL_MONTHS


def _term_months(data: Data, term: int) -> list[date]:
    """A month in which the next Knesset began belongs to that one."""
    starts = data.starts()
    after = [start for other, start in starts.items() if other > term]
    end = min(after).replace(day=1) - DAY if after else data.as_of
    # Unless this one still passed a law in it.
    return _months(starts[term], max([end, *(law.day for law in data.of(term) if law.day)]))


def recesses(sessions: list[KnessetSession], until: date) -> list[Period]:
    """The days between the sessions of one Knesset, and after its last one."""
    found = []
    for i, session in enumerate(sessions):
        if session.end_date is None:
            continue
        end = sessions[i + 1].start_date - DAY if i + 1 < len(sessions) else until
        if session.end_date < end:
            found.append(Period(start=session.end_date + DAY, end=end))
    return found


def pace(data: Data) -> Chart:
    starts = data.starts()
    drawn = [t for t in starts if t == TERM or (t > TERM and _ready(starts[t], data.as_of))]
    bars, away = [], []
    for term in drawn:
        laws, months = data.of(term), _term_months(data, term)
        breaks = recesses([s for s in data.sessions if s.term == term],
                          min(_next_month(months[-1]) - DAY, data.as_of))
        away += breaks
        for month in months:
            last = min(_next_month(month) - DAY, data.as_of)
            inside = [r for r in breaks if r.start <= last and r.end >= month]
            whole = any(r.start <= month and r.end >= last for r in inside)
            bars.append(Bar(
                key=f"{month:%Y-%m}", label=_month_name(month),
                list_title=f"החוקים שעברו בהצבעה הסופית ב{_month_name(month)}",
                laws=_ids(law for law in laws if law.day and law.day.replace(day=1) == month),
                month=Month(term=term, partial=data.as_of < _next_month(month) - DAY,
                            recess="whole" if whole else "part" if inside else None),
            ))
    full = [bar for bar in bars if not bar.month.partial]
    most, least = max(b.count for b in full), min(b.count for b in full)
    busiest = [bar for bar in full if bar.count == most]
    if len(busiest) == 1:
        busiest[0].highlight = True

    notes, lists = _no_vote([law for law in data.laws if law.term in drawn])
    notes.append(["פגרת האביב לא מופיעה במאגר, ולכן היא לא מסומנת. גם בפגרה המליאה מתכנסת לפעמים ומעבירה חוקים."])
    for term, start in starts.items():
        if term > TERM and term not in drawn:
            young = Measure(key=f"knesset-{term}", label=f"הכנסת ה־{term}",
                            list_title=f"החוקים שעברו בהצבעה הסופית בכנסת ה־{term}",
                            laws=_ids(law for law in data.of(term) if law.day))
            lists.append(young)
            passed = _link(young) if young.count else "אף חוק"
            verb = "עבר" if young.count <= 1 else "עברו"
            notes.insert(0, [f"בכנסת ה־{term}, שהחלה ב־{_day(start)}, {verb} עד {_day(data.as_of)} ", passed,
                             ". היא תצטרף לתרשים אחרי שישה חודשים מלאים."])
    return Chart(
        key="pace",
        title=f"קצב לא אחיד: בין {least or 'אפס'} ל־{most} חוקים בחודש",
        definition=["מספר החוקים בכל חודש, לפי תאריך ההצבעה הסופית בכנסת ולא לפי תאריך הפרסום."],
        period=_period(data), bars=bars, recesses=away, notes=notes, lists=lists,
    )


# --- 3. The rush before the long recess --------------------------------------

COUNTED = ["אף אחד", "אחד", "שניים", "שלושה", "ארבעה", "חמישה", "שישה"]


def rush(data: Data) -> Chart | None:
    sessions = [s for s in data.sessions if s.term == TERM and s.end_date and s.end_date <= data.as_of]
    if not sessions or len(sessions) >= len(COUNTED):
        return None
    laws = [law for law in data.of(TERM) if law.day]
    bars, lists, inside, late, days, waves = [], [], [], [], 0, 0
    for i, session in enumerate(sessions):
        year = session.end_date.year
        during = [law for law in laws if session.start_date <= law.day <= session.end_date]
        end = [law for law in during if law.day > session.end_date - RUSH_DAYS * DAY]
        length = (session.end_date - session.start_date).days + 1
        waves += len(end) * length >= RUSH_TIMES * RUSH_DAYS * len(during) > 0
        days, inside, late = days + length, inside + during, late + end
        ended = i == len(sessions) - 1 and any(term > TERM for term in data.starts())
        bars.append(Bar(
            key=str(year), label=f"קיץ {year}", laws=_ids(end),
            list_title=f"החוקים שעברו ב־{RUSH_DAYS} הימים שלפני פגרת הקיץ של {year}",
            remark=_percent(len(end), len(during)) if during else None,
        ))
        if ended:
            ending = [f"המושב האחרון הסתיים ב־{_day(session.end_date)}, לפני הבחירות. זה היה גם סוף הכנסת ה־{TERM}, "
                      f"ולכן קיץ {year} לא טיפוסי."]
    notes: list[Sentence] = [["האחוז ליד כל קיץ הוא מתוך כל החוקים שעברו באותו מושב."]]
    if ended:
        notes.append(ending)
    outside = Measure(key="outside", label="מחוץ למושבים", list_title="חוקים שעברו בהצבעה הסופית מחוץ למושבים",
                      laws=_ids(law for law in laws if law not in inside))
    if outside.count:
        notes.append(["לא נספרו כאן ", _link(outside), " שעברו בזמן הפגרה."])
        lists.append(outside)
    missing, more = _no_vote(data.of(TERM))
    notes += missing
    notes.append(["פגרת האביב לא מופיעה במאגר, ולכן ימיה נספרים כאן כימי מושב."])
    total = Measure(key="in-session", label="במושבים", laws=_ids(inside), list_title="החוקים שעברו בהצבעה הסופית במושבים")
    last = Measure(key="last-days", label="לפני הפגרה", laws=_ids(late),
                   list_title=f"החוקים שעברו ב־{RUSH_DAYS} הימים שלפני פגרות הקיץ")
    return Chart(
        key="rush",
        title=f"ב{COUNTED[waves]} מ{COUNTED[len(bars)]} קיצים, גל חוקים לפני הפגרה",
        definition=[
            f"החוקים שעברו בהצבעה הסופית ב־{RUSH_DAYS} הימים האחרונים לפני הפגרה הארוכה: ", _link(last),
            " מתוך ", _link(total, f"{total.count:,}"),
            f" שעברו במושבים. אלה {_percent(last.count, total.count)} מהחוקים ב־{_percent(RUSH_DAYS * len(bars), days)} "
            f"מהימים. „גל” הוא לפחות פי שניים מהקצב האחיד.",
        ],
        period=_period(data), bars=bars, notes=notes, lists=[last, total, *lists, *more],
    )


# --- 4. Laws for a limited time ----------------------------------------------

def _settled(differ: list[Law]) -> str:
    """How the answer was chosen for the laws on which the two readings differed."""
    by_law = sum(law.entry.law_url is not None for law in differ)
    how = "לפי כללים קבועים"
    if by_law == len(differ):
        how = "לפי הנוסח שפורסם"
    elif by_law:
        how += f", וב{'חוק אחד' if by_law == 1 else f'־{by_law} חוקים'} לפי הנוסח שפורסם"
    return ("שתי קריאות נפרדות של בינה מלאכותית הגיעו לתשובות שונות. "
            f"התשובה שמוצגת נקבעה {how}. אדם עוד לא אישר אותה.")


def temporary(data: Data) -> Chart | None:
    """Each law as it was passed: what happened to it later doesn't move it."""
    laws = data.of(TERM)
    whole = [law for law in laws if law.scope is Scope.whole]
    if not whole:
        return None
    groups = [
        ("extends", "כל החוק זמני, ומאריך הסדר קודם", "חוקים זמניים שמאריכים הסדר קודם",
         [law for law in whole if law.entry and law.entry.extends]),
        ("other", "כל החוק זמני, ולא מצאנו שהוא מאריך הסדר קודם", "חוקים זמניים שלא מצאנו שהם מאריכים הסדר קודם",
         [law for law in whole if not (law.entry and law.entry.extends)]),
        ("part", "רק חלק מהחוק זמני", "חוקים שרק חלק מהם זמני", [law for law in laws if law.scope is Scope.part]),
        ("not-found", "לא מצאנו הגבלת זמן", "חוקים שלא מצאנו בהם הגבלת זמן",
         [law for law in laws if law.scope in (Scope.none, None)]),
    ]
    bars = [
        Bar(key=key, label=label, list_title=title, laws=_ids(group),
            remark=_percent(len(group), len(laws)), highlight=key in ("extends", "other"))
        for key, label, title, group in groups
    ]
    total = Measure(key="whole", label="כל החוק זמני", list_title="חוקים שנקבעו מראש לזמן מוגבל", laws=_ids(whole))
    unread = [law for law in laws if law.scope is None]
    read = Measure(key="read", label="נקראו", list_title="חוקים שנקראו, ולא מצאנו בהם הגבלת זמן",
                   laws=_ids(law for law in laws if law.scope is Scope.none))
    searched = Measure(key="searched", label="לא נקראו", laws=_ids(unread),
                       list_title="חוקים שלא נקראו, כי לא מצאנו בהם מילים שקשורות לזמן")
    untold = Measure(key="no-summary", label="בלי תקציר", laws=_ids(law for law in unread if not law.summarised),
                     list_title="חוקים בלי תקציר רשמי, שרק בשמם חיפשנו הגבלת זמן")
    # A law leaves this list when a person confirms it.
    differ = [law for law in laws if law.entry and law.entry.disputed and not law.entry.confirmed_by]
    disputed = Measure(key="disputed", label="הקריאות נבדלו", list_title="חוקים ששתי הקריאות שלהם לא הסכימו",
                       list_about=_settled(differ), laws=_ids(differ))

    notes: list[Sentence] = [["חוק שהאריך הסדר קודם נספר כחוק נוסף."]]
    found: Sentence = ["„לא מצאנו” כולל ", _link(read), " שנקראו"]
    if searched.count:
        found += [", ו־", _link(searched), " שלא נקראו, כי חיפוש של מילים שקשורות לזמן לא מצא בהם דבר"]
    if untold.count:
        found += [". ל־", _link(untold, f"{untold.count:,}"), " מהם אין תקציר רשמי, ולכן חיפשנו רק בשם"]
    notes.append([*found, "."])
    if disputed.count:
        notes.append(["כל תקציר שנקרא, נקרא פעמיים בנפרד. ב־", _link(disputed), " הקריאות נבדלו, ולכן המספרים עוד יכולים להשתנות מעט."])

    entries = [law.entry for law in laws if law.entry]
    confirmed = sum(entry.confirmed_by is not None for entry in entries)
    by_ai = None
    if confirmed < len(entries):
        by_ai = "הגבלות הזמן זוהו בבינה מלאכותית, " + ("ורק חלקן אושרו בידי אדם." if confirmed else "ואף אדם עוד לא אישר אותן.")
    return Chart(
        key="temporary",
        title=f"{total.count} מתוך {len(laws)} חוקים נקבעו מראש לזמן מוגבל",
        definition=[_link(bars[0], f"{bars[0].count:,}"), " מתוך ", _link(total, f"{total.count:,}"),
                    " מאריכים הסדר קודם. כל חוק נספר לפי מה שנקבע בו כשהתקבל, גם אם הוארך, הפך לקבוע או בוטל אחר כך."],
        period=_period(data), by_ai=by_ai, bars=bars, notes=notes,
        lists=[m for m in (total, read, searched, untold, disputed) if m.count],
    )


# --- 5. Who makes the laws ---------------------------------------------------

# The feed's word, the key in the list's address, and ours.
INITIATIVES = {
    "ממשלתית": ("government", "הצעה ממשלתית"),
    "פרטית": ("private", "הצעה פרטית"),
    "ועדה": ("committee", "הצעה של ועדה"),
}


def makers(data: Data) -> Chart | None:
    laws = data.of(TERM)
    groups: dict[str | None, list[Law]] = defaultdict(list)
    for law in laws:
        groups[law.initiative].append(law)
    known = sorted((k for k in groups if k), key=lambda k: -len(groups[k]))
    if not known:
        return None
    bars = []
    for name in known:
        key, label = INITIATIVES.get(name, (fingerprint(name), name))
        bars.append(Bar(
            key=key, label=label, laws=_ids(groups[name]), list_title=f"חוקים שהתחילו כ{label}",
            remark=_percent(len(groups[name]), len(laws)), highlight=name == known[0],
        ))
    unknown = Measure(key="unknown", label="לא צוין", list_title="חוקים שהמאגר לא מציין מי יזם אותם",
                      laws=_ids(groups[None]))
    return Chart(
        key="makers",
        title=f"{bars[0].count} מתוך {len(laws)} חוקים התחילו כ{bars[0].label}",
        definition=["החוקים שהתקבלו, לפי מי שהגיש את ההצעה: הממשלה, חברי כנסת או ועדה של הכנסת."],
        period=_period(data), bars=bars,
        notes=[["ב־", _link(unknown), " המאגר לא מציין מי הגיש."]] if unknown.count else [],
        lists=[unknown] if unknown.count else [],
    )


# --- 6. Private bills --------------------------------------------------------

def private_bills(data: Data) -> Chart | None:
    counts = data.counts
    passed = [law for law in data.of(TERM) if law.initiative == PRIVATE_NAME]
    if counts is None or not counts.submitted:
        return None
    bars = [
        Bar(key="submitted", label="הוגשו", laws=None, stored_count=counts.submitted, source_url=counts.source_url),
        Bar(key="passed", label="עברו בשמן", laws=_ids(passed), list_title="הצעות חוק פרטיות שעברו בשמן",
            remark=_percent(len(passed), counts.submitted)),
        Bar(key="merged", label="מוזגו בחוק אחר שעבר", laws=None, stored_count=counts.merged_into_passed,
            source_url=counts.source_url, remark=_percent(counts.merged_into_passed, counts.submitted)),
    ]
    return Chart(
        key="private",
        title=f"מתוך {counts.submitted:,} הצעות חוק פרטיות, {len(passed)} עברו בשמן ועוד "
              f"{counts.merged_into_passed} מוזגו בחוקים שעברו",
        definition=["הצעות חוק שהגישו חברי כנסת, ומה קרה להן. האחוזים הם מתוך כל ההצעות שהוגשו."],
        period=_period(data), bars=bars,
        notes=[
            ["מיזוג לא מעיד שתוכן ההצעה נשמר. נספרו גם הצעות שמוזגו בהצעה אחרת, שמוזגה בעצמה בחוק שעבר."],
            ["הצעות שלא הפכו לחוק לא מופיעות באתר, ולכן למספר שלהן אין רשימה כאן. "
             f"הן נספרו במאגר ב־{_day(israeli_day(counts.checked_at))}."],
        ],
    )


# --- 7. Where laws are made --------------------------------------------------

SPECIAL = re.compile(r"הוועדה המיוחדת .*חוק|הוועדה לדיון בהצעת חוק")
JOINT = "הוועדה המשותפת"


def _in(name: str) -> str:
    """„בוועדת הכספים”, „בוועדה לביטחון לאומי”."""
    return re.sub("^(הו?|)ועד", "בוועד", name)


def committees(data: Data) -> Chart | None:
    laws = data.of(TERM)
    groups: dict[str | None, list[Law]] = defaultdict(list)
    for law in laws:
        name = law.committee
        if name and name.startswith(JOINT):
            name = "ועדות משותפות"
        elif name and SPECIAL.match(name):
            name = "ועדות מיוחדות לחוק מסוים"
        groups[name].append(law)
    missing = groups.pop(None, [])
    if not groups:
        return None
    # The largest first; equal ones by name.
    ordered = sorted(groups.items(), key=lambda g: (-len(g[1]), g[0]))
    bars = [
        Bar(key=fingerprint(name), label=name, laws=_ids(group),
            list_title=f"חוקים שהוכנו {_in(name)}",
            remark=_percent(len(group), len(laws)), highlight=i == 0)
        for i, (name, group) in enumerate(ordered)
    ]
    unknown = Measure(key="unknown", label="לא צוינה", list_title="חוקים שהמאגר לא מציין באיזו ועדה טופלו",
                      laws=_ids(missing))
    notes: list[Sentence] = [["ועדות שהוקמו במשותף, או במיוחד לחוק מסוים, מקובצות יחד. שמן המלא מופיע ברשימה."]]
    if unknown.count:
        notes.append(["ב־", _link(unknown), " המאגר לא מציין ועדה."])
    return Chart(
        key="committees",
        title=f"{bars[0].count} מתוך {len(laws)} חוקים הוכנו {_in(bars[0].label)}",
        definition=["החוקים שהתקבלו, לפי הוועדה שהכינה אותם להצבעה."],
        period=_period(data), bars=bars, notes=notes, lists=[unknown] if unknown.count else [],
    )


# --- A fact without a chart --------------------------------------------------

WAR = "חרבות ברזל"


def war(data: Data) -> Chart | None:
    named = Measure(key="named", label=WAR, list_title=f"חוקים ש„{WAR}” מופיע בשמם",
                    laws=_ids(law for law in data.of(TERM) if WAR in law.title))
    if not named.count:
        return None
    return Chart(
        key="war", title=f"„{WAR}” בשמות החוקים",
        definition=["הביטוי „", WAR, "” מופיע בשם של ", _link(named), "."],
        period=_period(data), bars=[], lists=[named],
        notes=[["הספירה היא לפי השם בלבד. יש חוקים שעוסקים במלחמה בלי שזה כתוב בשמם, ולכן זה לא מספר חוקי המלחמה."]],
    )


CHARTS = (decided, pace, rush, temporary, makers, private_bills, committees, war)


async def trends(db: AsyncSession) -> TrendsOut:
    recorded = (
        select(func.count()).where(VoteRecord.vote_id == FinalVote.id).correlate(FinalVote).scalar_subquery()
    )
    rows = (await db.execute(
        select(
            Decision.id, Decision.term, Decision.title, Decision.initiative, Decision.committee,
            Decision.vote_checked_at, FinalVote.voted_at, FinalVote.method, recorded.label("recorded"),
            Decision.external_id, Validity.scope,
            (func.coalesce(Decision.official_summary, "") != "").label("summarised"),
        )
        .outerjoin(FinalVote)
        .outerjoin(Validity, Validity.decision_id == Decision.id)
        # A law that was never looked up says nothing about its vote.
        .where(Decision.source == DecisionSource.knesset_law, Decision.vote_checked_at.is_not(None))
    )).all()
    sessions = list(await db.scalars(select(KnessetSession).order_by(KnessetSession.start_date)))
    if not any(row.term == TERM for row in rows) or not any(s.term == TERM for s in sessions):
        return TrendsOut(as_of=None, voted_on={}, charts=[])
    entries = {str(entry.bill): entry for entry in KNOWN_VALIDITY}
    laws = [
        Law(row.id, row.term, row.title, row.initiative, row.committee,
            day=israeli_day(row.voted_at) if row.voted_at else None,
            recorded=row.recorded if row.voted_at and row.method is not VoteMethod.show_of_hands else None,
            summarised=row.summarised, scope=row.scope,
            # An entry whose summary changed isn't in the database until it is read again.
            entry=entries.get(row.external_id) if row.scope else None)
        for row in rows
    ]
    data = Data(
        as_of=israeli_day(max(row.vote_checked_at for row in rows)),
        laws=laws, sessions=sessions, counts=await db.get(BillCounts, TERM),
    )
    return TrendsOut(
        as_of=data.as_of,
        voted_on={law.id: law.day for law in laws if law.day},
        charts=[chart for make in CHARTS if (chart := make(data))],
    )
