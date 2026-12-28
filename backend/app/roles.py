"""Imports the roles that people held in the Knesset and the government, from the Knesset's feed.

A row we can't place is left out and named in the report, never guessed, and the others are saved.
"""

import re
from dataclasses import dataclass, field

from datetime import date, datetime, timezone

import httpx
from sqlalchemy import Row, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .covered import FIRST_COVERED_TERM
from .knesset import LONG_PAUSES, feed_day, read_list
from .models import (
    Base, Committee, EarlierFaction, EarlierService, Ministry, MinistryId, Person, Role, RoleKind, RoleRead,
)
from .people import forget_people
from .role_corrections import MINISTRY_NAMES, correct, missing, spelled

# The feed's ids of its positions.
POSITIONS: dict[RoleKind, tuple[int, ...]] = {
    RoleKind.prime_minister: (45,),
    RoleKind.alternate_prime_minister: (73,),
    RoleKind.acting_prime_minister: (51,),
    RoleKind.deputy_prime_minister: (50, 65, 31),
    RoleKind.minister: (39, 57),
    RoleKind.deputy_minister: (40, 59, 285079, 285080),
    RoleKind.speaker: (122, 123),
    RoleKind.acting_speaker: (285078,),
    RoleKind.deputy_speaker: (70, 71),
    RoleKind.opposition_head: (130, 131),
    RoleKind.coalition_chair: (29, 30),
    RoleKind.faction_chair: (48,),
    RoleKind.committee_chair: (41,),
    RoleKind.committee_member: (42, 66),
    RoleKind.committee_substitute: (67,),
    RoleKind.committee_observer: (663,),
}
KINDS = {position: kind for kind, positions in POSITIONS.items() for position in positions}
# A member of the Knesset and of a faction. In the covered Knessets the votes' import has them.
IN_THE_KNESSET = {43, 61}
IN_A_FACTION = 54
# What the feed's rows bring of a person. It also has their e-mail address and gender, which we don't ask for.
PERSON = "KNS_Person($select=Id,FirstName,LastName)"

HEADS = {RoleKind.prime_minister, RoleKind.alternate_prime_minister, RoleKind.acting_prime_minister,
         RoleKind.deputy_prime_minister}
MINISTERS = {RoleKind.minister, RoleKind.deputy_minister}
IN_COMMITTEE = {RoleKind.committee_chair, RoleKind.committee_member, RoleKind.committee_substitute,
                RoleKind.committee_observer}

# The feed's number for the council that sat before the first Knesset. Of its rows we keep only
# these kinds of roles: the provisional government went on into the first one.
BEFORE_THE_FIRST = 0
KEPT_FROM_BEFORE = HEADS | MINISTERS

# Ministries that go on under another name, without "משרד". Only these are joined: one name of the
# ministry, and its other names. Beside each is the government's decision that AI read in a copy,
# or None if nobody checked the join against a decision.
SAME_MINISTRY: dict[str, dict[str, str | None]] = {
    "ביטחון הפנים": {"ביטחון לאומי": "22, 8 January 2023", "ביטחון פנים": None},
    "התפוצות": {
        "התפוצות והמאבק באנטישמיות": "100, 5 February 2023", "ירושלים והתפוצות": "6, May 2015", "ההסברה והתפוצות": None,
    },
    "פיתוח הפריפריה, הנגב והגליל": {"הנגב, הגליל והחוסן הלאומי": "109, 5 February 2023"},
    "החקלאות ופיתוח הכפר": {"החקלאות וביטחון המזון": "1937, 30 June 2024"},
    # Of the last, decisions 2732 and 130 say only a part.
    "האנרגיה": {"האנרגיה והתשתיות": "130, 19 February 2023", "התשתיות הלאומיות": None},
    "העלייה והקליטה": {"העלייה, הקליטה והתפוצות": None, "קליטת עלייה": None},
    # Not משרד ירושלים ומסורת ישראל, which decision 60 set up as a ministry of its own.
    "ירושלים ומורשת": {"המורשת": "90, 29 January 2023", "המורשת, החוסן הלאומי והלכידות החברתית": None},
    # Not משרד העבודה of the 37th government.
    "הרווחה והביטחון החברתי": {
        "העבודה והרווחה": None,
        "הרווחה והשירותים החברתיים": "1754, 31 July 2016; 133, 19 July 2021; 349, 22 August 2021",
        "העבודה, הרווחה והשירותים החברתיים": "1754, 31 July 2016; 133, 19 July 2021; 349, 22 August 2021",
    },
    "שוויון חברתי": {"שוויון חברתי וקידום מעמד האישה": "1316, date not known", "אזרחים ותיקים": "335, 4 August 2015"},
    "ההתיישבות והמשימות הלאומיות": {"ההתיישבות": "137, 19 February 2023"},
    "הכלכלה והתעשייה": {"הכלכלה": "783, 29 November 2015"},
    "החדשנות, המדע והטכנולוגיה": {
        "המדע": None,
        "המדע והטכנולוגיה": "2590, 2 April 2017; 129, 19 July 2021",
        "המדע, הטכנולוגיה והחלל": "2590, 2 April 2017; 129, 19 July 2021",
    },
    "החינוך": {"החינוך והתרבות": None, "החינוך, התרבות והספורט": None},
    "התחבורה והבטיחות בדרכים": {"התחבורה": None, "התחבורה, התשתיות הלאומיות והבטיחות בדרכים": None},
}
FIRST_NAME = {other: name for name, others in SAME_MINISTRY.items() for other in others}
# Names that different ministries had, so rows are never joined by them.
SHARED_NAMES = {"נושאים אסטרטגיים", "ההסברה"}
WITHOUT_PORTFOLIO = "בלי תיק"
# Ministries without a minister now whose field another one has, by their latest names. Kept by hand.
FIELD_MOVED_TO = {"משרד העבודה": "משרד העבודה והרווחה"}

# More than this share of the rows gone at once is a fault in the feed, not news.
MOST_GONE = 0.02

_STANDS_IN = r"ממלאת? מקום "
SUBSTITUTE = "מילוי מקום בוועדה"
_DEPUTY_PRIME = r"ה?משנה לראש הממשלה|(?:סגן|סגנית) ראש הממשלה"
# Titles that we take from the feed's own text of the row. Any other is shown as its position.
_FITS = {
    RoleKind.prime_minister: re.compile(r"ראש הממשלה(?: בפועל)?$"),
    RoleKind.acting_prime_minister: re.compile(rf"{_STANDS_IN}ראש הממשלה$"),
    RoleKind.deputy_prime_minister: re.compile(rf"(?:{_DEPUTY_PRIME})(?: |$)"),
    # A prime minister's row as a minister says "ראש הממשלה".
    RoleKind.minister: re.compile(rf"(?:{_STANDS_IN})?(?:ה?שר[הת]?|{_DEPUTY_PRIME}|אחראי על)(?: |$)|ראש הממשלה$"),
    RoleKind.deputy_minister: re.compile(rf"(?:{_STANDS_IN})?סג(?:ן|נית) ה?שר[הת]?(?: |$)"),
}


class TooManyGone(Exception):
    """The feed suddenly lacks many roles that it had."""


def ministry_key(id_: int, name: str) -> str:
    """The same for every name of one ministry. The feed's id counts only where a name isn't enough."""
    bare = re.sub(r"^(?:המשרד ל|משרד )", "", " ".join(name.split()))
    return f"{bare} {id_}" if bare in SHARED_NAMES else FIRST_NAME.get(bare, bare)


@dataclass
class RolesRead:
    people: dict[int, dict]
    committees: dict[int, dict]
    # {the feed's id: (its name, the latest government and day it was used)}
    ministries: dict[int, tuple[str, tuple[int, date]]]
    roles: dict[int, dict]
    # Whether these are the roles from before the covered Knessets. The two never touch each other.
    older: bool = False
    # When people were members of the Knesset and of factions. Written only of the older part.
    service: dict[int, dict] = field(default_factory=dict)
    factions: dict[int, dict] = field(default_factory=dict)
    # Rows that were left out, and titles that we didn't take. For the report.
    left_out: list[str] = field(default_factory=list)
    odd_titles: list[str] = field(default_factory=list)
    # Rows without an end, of a covered Knesset that isn't the latest. Kept, since the feed may be late.
    still_open: list[str] = field(default_factory=list)
    # What we know to be wrong in the feed, by role_corrections.
    corrections: list[str] = field(default_factory=list)


def _same_words(text: str) -> str:
    return re.sub(r"[–־-]", " ", text).removeprefix("ה")


def _title(kind: RoleKind, row: dict, position: str) -> tuple[str, bool]:
    """The title in the feed's words, without its spelling mistakes, and whether its own duty text was refused."""
    duty = spelled(" ".join((row["DutyDesc"] or "").split()))
    own = spelled(" ".join(position.split()))
    if kind is RoleKind.committee_substitute:
        # Said the same of everyone, since we don't know who is a man and who is a woman.
        own = SUBSTITUTE
    elif own.startswith('מ"מ '):
        # For a row whose own text doesn't say it.
        own = own.replace('מ"מ ', "מילוי מקום של ")
    title, odd = _words(kind, row, duty, own)
    # A temporary role is never shown as the full one.
    if (temporary := re.search(r"\bזמנית?\b", duty)) and not re.search(r"\bזמנית?\b", title):
        return f"{title} ({temporary[0]})", True
    return title, odd


def _words(kind: RoleKind, row: dict, duty: str, own: str) -> tuple[str, bool]:
    if kind in _FITS:
        title, odd = (duty, False) if _FITS[kind].match(duty) else (own, bool(duty))
        # "שר משרד הבריאות" is the minister. "שר במשרד האוצר" is another title.
        if (short := re.sub(r"^((?:ממלאת? מקום )?ה?שר[הת]?) משרד ה", r"\1 ה", title)) != title:
            title, odd = short, True
        if row["GovMinistryName"] == WITHOUT_PORTFOLIO and WITHOUT_PORTFOLIO not in title:
            title += f" {WITHOUT_PORTFOLIO}"
        return title, odd
    if duty == "סגן יושבת-ראש הכנסת":
        # A man and his chairwoman.
        return duty, False
    # The feed's texts for committees are clumsy, so nobody compares them.
    odd = bool(duty) and kind not in IN_COMMITTEE and _same_words(duty) != _same_words(own)
    return own, odd


def place(rows: list[dict], positions: list[dict], committees: list[dict]) -> RolesRead:
    """What to store of the feed's rows. Each has its KNS_Person."""
    names = {p["Id"]: p["Description"].strip() for p in positions}
    read = RolesRead({}, {c["Id"]: {
        "name": c["Name"].strip(), "term": c["KnessetNum"], "kind": c["CommitteeTypeDesc"].strip(),
        "parent_id": c["ParentCommitteeID"],
    } for c in committees}, {}, {})
    for committee in read.committees.values():
        if committee["parent_id"] not in read.committees:
            committee["parent_id"] = None

    latest = max((row["KnessetNum"] or 0 for row in rows), default=0)
    from_before = 0
    for row in rows:
        id_, position, person = row["Id"], row["PositionID"], row["KNS_Person"]
        about = {"first_name": person["FirstName"].strip(), "last_name": person["LastName"].strip()}
        who = f"row {id_}, {about['first_name']} {about['last_name']} ({row['PersonID']})"
        kind, term = KINDS.get(position), row["KnessetNum"]
        what = names.get(position) or row["DutyDesc"] or "no name"
        if term is None:
            read.left_out.append(f"{who}: {what}, without the number of a Knesset")
            continue
        if term == BEFORE_THE_FIRST and kind not in KEPT_FROM_BEFORE:
            from_before += 1
            continue
        if kind is None and position not in IN_THE_KNESSET and position != IN_A_FACTION:
            read.left_out.append(f"{who}: unknown position {position}, {what}")
            continue
        start = feed_day(row["StartDate"])
        end = feed_day(row["FinishDate"]) if row["FinishDate"] else date.max
        # The feed has hours, and a role of less than a day can seem to end before it starts.
        if start > end:
            read.left_out.append(f"{who}: it starts on {start} and ends on {end}")
            continue
        title = kind and (" ".join((row["DutyDesc"] or "").split()) or names.get(position, ""))
        if title and (right := correct(id_, row["PersonID"], title, start, end, row["GovMinistryID"])):
            read.corrections.append(f"{who}: {right.said}")
            if right.end is None:
                continue
            row, start, end = row | right.fields, right.start, right.end
        if end == date.max and term < FIRST_COVERED_TERM:
            # Without an end it would be held now.
            read.left_out.append(f"{who}: {what}, from {start} and without an end, though Knesset {term} is over")
            continue
        if end == date.max and term < latest:
            read.still_open.append(f"{who}: {what}, from {start}, in Knesset {term}")
        if kind is None:
            read.people[row["PersonID"]] = about
            period = {"person_id": row["PersonID"], "term": term, "start_date": start, "end_date": end}
            if position == IN_A_FACTION:
                read.factions[id_] = period | {"faction_id": row["FactionID"], "faction_name": row["FactionName"].strip()}
            else:
                read.service[id_] = period
            continue
        committee = row["CommitteeID"] if kind in IN_COMMITTEE else None
        if kind in IN_COMMITTEE and committee not in read.committees:
            read.left_out.append(f"{who}: unknown committee {committee}, {row['CommitteeName']}")
            continue
        title, odd = _title(kind, row, names.get(position, ""))
        ministry = None
        if kind in HEADS | MINISTERS and row["GovMinistryName"] != WITHOUT_PORTFOLIO:
            ministry = row["GovMinistryID"]
            if ministry is None and WITHOUT_PORTFOLIO not in title:
                read.left_out.append(f"{who}: {title}, without a ministry")
                continue
        if odd:
            read.odd_titles.append(f"{who}: the feed says „{row['DutyDesc'].strip()}”, and we show „{title}”")
        if ministry is not None:
            used = (row["GovernmentNum"] or 0, start)
            name, last = read.ministries.get(ministry, ("", (0, date.min)))
            read.ministries[ministry] = ((MINISTRY_NAMES[ministry].right if ministry in MINISTRY_NAMES else row["GovMinistryName"]).strip(), max(last, used))
        read.people[row["PersonID"]] = about
        read.roles[id_] = {
            "person_id": row["PersonID"], "kind": kind, "title": title, "term": row["KnessetNum"],
            "government": row["GovernmentNum"], "committee_id": committee, "ministry_id": ministry,
            "acting": kind in MINISTERS and re.match(_STANDS_IN, title) is not None or title == "ראש הממשלה בפועל",
            "faction_id": row["FactionID"] if kind is RoleKind.faction_chair else None,
            "faction_name": row["FactionName"] if kind is RoleKind.faction_chair else None,
            "start_date": start, "end_date": end,
        }
    if from_before:
        read.left_out.append(f"{from_before} rows of the council before the first Knesset, all but its government's")
    return read


async def read_roles(client: httpx.AsyncClient) -> RolesRead:
    since = f"KnessetNum ge {FIRST_COVERED_TERM}"
    positions = await read_list(client, "KNS_Position")
    committees = await read_list(client, "KNS_Committee", filter=since)
    rows = await read_list(client, "KNS_PersonToPosition", filter=since, expand=PERSON)
    read = place(rows, positions, committees)
    read.corrections += missing({row["Id"] for row in rows}, older=False)
    return read


async def read_older_roles(client: httpx.AsyncClient) -> RolesRead:
    """What everyone did before the covered Knessets, and when they were members."""
    before = f"KnessetNum lt {FIRST_COVERED_TERM}"
    # Over 200 pages, so a bad minute of the feed must not end it.
    rows = await read_list(client, "KNS_PersonToPosition", pauses=LONG_PAUSES, filter=before, expand=PERSON)
    positions = await read_list(client, "KNS_Position")
    committees = await read_list(client, "KNS_Committee", pauses=LONG_PAUSES, filter=before)
    read = place(rows, positions, committees)
    read.older = True
    read.corrections += missing({row["Id"] for row in rows}, older=True)
    # Those that nobody was on.
    used = {role["committee_id"] for role in read.roles.values()}
    used |= {read.committees[id_]["parent_id"] for id_ in used if id_}
    read.committees = {id_: fields for id_, fields in read.committees.items() if id_ in used}
    return read


def _update(row: object, fields: dict) -> bool:
    """Whether anything changed."""
    changed = {name: value for name, value in fields.items() if getattr(row, name) != value}
    for name, value in changed.items():
        setattr(row, name, value)
    return bool(changed)


async def _write_ministries(db: AsyncSession, read: RolesRead) -> None:
    ids = {row.id: row for row in await db.scalars(select(MinistryId))}
    # Ours keep their ids, since those are in the addresses of their pages.
    ours: dict[str, Ministry] = {}
    taken: set[int] = set()
    # When two become one, the older of ours stays: it is the one that has a page.
    for row in sorted(ids.values(), key=lambda row: (row.ministry_id, row.id)):
        if row.ministry_id not in taken and ministry_key(row.id, row.name) not in ours:
            ours[ministry_key(row.id, row.name)] = row.ministry
            taken.add(row.ministry_id)
    latest: dict[str, tuple[tuple[int, date], str]] = {}
    for id_, (name, last) in read.ministries.items():
        key = ministry_key(id_, name)
        latest[key] = max(latest.get(key, ((0, date.min), "")), (last, name))
    for key, (_, name) in sorted(latest.items()):
        if key not in ours:
            ours[key] = Ministry(name=name)
            db.add(ours[key])
        elif not read.older:
            # An earlier name never replaces a later one.
            _update(ours[key], {"name": name})
    await db.flush()
    for id_, (name, _) in read.ministries.items():
        if id_ not in ids:
            ids[id_] = MinistryId(id=id_, name=name)
            db.add(ids[id_])
        ids[id_].name, ids[id_].ministry = name, ours[ministry_key(id_, name)]
    await db.flush()


async def _stored(db: AsyncSession, model: type[Base], *which) -> dict[int, Row]:
    """By id. Plain rows, since the older part has over ten thousand."""
    return {row.id: row for row in await db.execute(select(model.__table__).where(*which))}


def _gone(what: str, stored: dict[int, Row], found: dict[int, dict]) -> set[int]:
    gone = stored.keys() - found.keys()
    if len(gone) > MOST_GONE * len(stored):
        raise TooManyGone(f"{len(gone)} of {len(stored)} {what} are gone from the feed: {sorted(gone)[:10]}")
    return gone


async def _write(db: AsyncSession, model: type[Base], stored: dict[int, Row], found: dict[int, dict]) -> tuple[int, int]:
    """Add what is new and update what changed. Returns how many of each."""
    new = [{"id": id_} | fields for id_, fields in found.items() if id_ not in stored]
    changed = [{"id": id_} | fields for id_, fields in found.items()
               if id_ in stored and any(getattr(stored[id_], name) != value for name, value in fields.items())]
    if new:
        await db.execute(insert(model), new)
    if changed:
        await db.execute(update(model), changed)
    return len(new), len(changed)


async def write_roles(db: AsyncSession, read: RolesRead) -> dict[str, int]:
    """Make the roles what the feed says: only what changed is written. The caller commits."""
    parts = [(Role, "roles", read.roles, (Role.term < FIRST_COVERED_TERM if read.older else Role.term >= FIRST_COVERED_TERM,))]
    if read.older:
        parts += [(EarlierService, "periods of service", read.service, ()), (EarlierFaction, "periods in factions", read.factions, ())]
    # Every part is looked at before anything is written: if one can't be right, none of them is.
    work = []
    for model, what, found, which in parts:
        stored = await _stored(db, model, *which)
        work.append((model, stored, found, _gone(what, stored, found)))

    # The others in `read.people` had only rows that the votes' import stores.
    needed = {fields["person_id"] for _, _, found, _ in work for fields in found.values()}
    known = await _stored(db, Person)
    await _write(db, Person, known, {id_: about for id_, about in read.people.items() if id_ in needed or id_ in known})
    # A parent first.
    await _write(db, Committee, await _stored(db, Committee),
                 dict(sorted(read.committees.items(), key=lambda c: c[1]["parent_id"] is not None)))
    await _write_ministries(db, read)

    counts = []
    for model, stored, found, gone in work:
        counts.append((*await _write(db, model, stored, found), len(gone)))
        if gone:
            await db.execute(delete(model).where(model.id.in_(gone)))
    # What nothing refers to any more.
    await db.execute(delete(MinistryId).where(MinistryId.id.not_in(
        select(Role.ministry_id).where(Role.ministry_id.is_not(None)))))
    await db.execute(delete(Ministry).where(Ministry.id.not_in(select(MinistryId.ministry_id))))
    await forget_people(db)
    db.add(RoleRead(read_at=datetime.now(timezone.utc), older=read.older))
    new, changed, gone = counts[0]
    return {"roles": len(read.roles), "new": new, "changed": changed, "gone": gone}
