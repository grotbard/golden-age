"""Imports the roles that people held in the Knesset and the government, from the Knesset's feed.

A row we can't place is left out and named in the report, never guessed, and the others are saved.
"""

import re
from dataclasses import dataclass, field

from datetime import date, datetime, timezone
from itertools import batched

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .covered import FIRST_COVERED_TERM
from .knesset import read_list
from .models import MEMBERS, Committee, EarlierService, Ministry, MinistryId, Person, Role, RoleKind, RoleRead
from .role_corrections import correct, missing, spelled
from .votes import israeli_day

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
# A member of the Knesset and of a faction: service_periods and faction_memberships have them.
ELSEWHERE = {43, 61, 54}
IN_THE_KNESSET = {43, 61}

HEADS = {RoleKind.prime_minister, RoleKind.alternate_prime_minister, RoleKind.acting_prime_minister,
         RoleKind.deputy_prime_minister}
MINISTERS = {RoleKind.minister, RoleKind.deputy_minister}
IN_COMMITTEE = {RoleKind.committee_chair, RoleKind.committee_member, RoleKind.committee_substitute,
                RoleKind.committee_observer}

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
# In one request, so that its address isn't too long.
PEOPLE_AT_ONCE = 9

_STANDS_IN = r"ממלאת? מקום "
_FITS = {
    # A prime minister's row as a minister says "ראש הממשלה".
    RoleKind.minister: re.compile(rf"(?:{_STANDS_IN})?ה?שר[הת]?(?: |$)|ראש הממשלה$"),
    RoleKind.deputy_minister: re.compile(rf"(?:{_STANDS_IN})?סג(?:ן|נית) ה?שרה?(?: |$)"),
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
    # When people were members of the Knesset. Kept only of the older part: service_periods has the other.
    service: dict[int, dict] = field(default_factory=dict)
    # Rows that were left out, and titles that we didn't take. For the report.
    left_out: list[str] = field(default_factory=list)
    odd_titles: list[str] = field(default_factory=list)
    # What we know to be wrong in the feed, by role_corrections.
    corrections: list[str] = field(default_factory=list)


def _same_words(text: str) -> str:
    return re.sub(r"[–־-]", " ", text).removeprefix("ה")


def _title(kind: RoleKind, row: dict, position: str, woman: bool) -> tuple[str, bool]:
    """The title in the feed's words, without its spelling mistakes, and whether its own duty text was refused."""
    duty = spelled(" ".join((row["DutyDesc"] or "").split()))
    own = spelled(" ".join(position.split())).replace('מ"מ', "ממלאת מקום" if woman else "ממלא מקום")
    title, odd = _words(kind, row, duty, own)
    # A temporary role is never shown as the full one.
    if (temporary := re.search(r"\bזמנית?\b", duty)) and not re.search(r"\bזמנית?\b", title):
        return f"{title} ({temporary[0]})", True
    return title, odd


def _words(kind: RoleKind, row: dict, duty: str, own: str) -> tuple[str, bool]:
    if kind in MINISTERS:
        title, odd = (duty, False) if _FITS[kind].match(duty) else (own, bool(duty))
        # "שר משרד הבריאות" is the minister. "שר במשרד האוצר" is another title.
        if (short := re.sub(r"^((?:ממלאת? מקום )?ה?שר[הת]?) משרד ה", r"\1 ה", title)) != title:
            title, odd = short, True
        if row["GovMinistryName"] == WITHOUT_PORTFOLIO and WITHOUT_PORTFOLIO not in title:
            title += f" {WITHOUT_PORTFOLIO}"
        return title, odd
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

    for row in rows:
        id_, position, person = row["Id"], row["PositionID"], row["KNS_Person"]
        gender = (person["GenderDesc"] or "").strip() or None
        about = {"first_name": person["FirstName"].strip(), "last_name": person["LastName"].strip(), "gender": gender}
        who = f"row {id_}, {about['first_name']} {about['last_name']} ({row['PersonID']})"
        kind = KINDS.get(position)
        if position in ELSEWHERE:
            read.people[row["PersonID"]] = about
            if position not in IN_THE_KNESSET:
                continue
        elif kind is None:
            read.left_out.append(f"{who}: unknown position {position}, {names.get(position) or row['DutyDesc'] or 'no name'}")
            continue
        # The feed has hours, and a role of less than a day can seem to end before it starts.
        start = israeli_day(row["StartDate"])
        end = israeli_day(row["FinishDate"]) if row["FinishDate"] else date.max
        if start > end:
            read.left_out.append(f"{who}: it starts on {start} and ends on {end}")
            continue
        if kind is None:
            read.service[id_] = {"person_id": row["PersonID"], "start_date": start, "end_date": end}
            continue
        duty = " ".join((row["DutyDesc"] or "").split())
        if right := correct(id_, row["PersonID"], duty or names.get(position, ""), start, end, row["GovMinistryID"]):
            read.corrections.append(f"{who}: {right.said}")
            if right.end is None:
                continue
            row, start, end = row | right.fields, right.start, right.end
        committee = row["CommitteeID"] if kind in IN_COMMITTEE else None
        if kind in IN_COMMITTEE and committee not in read.committees:
            read.left_out.append(f"{who}: unknown committee {committee}, {row['CommitteeName']}")
            continue
        title, odd = _title(kind, row, names.get(position, ""), gender == "נקבה")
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
            read.ministries[ministry] = (row["GovMinistryName"].strip(), max(last, used))
        read.people[row["PersonID"]] = about
        read.roles[id_] = {
            "person_id": row["PersonID"], "kind": kind, "title": title, "term": row["KnessetNum"],
            "government": row["GovernmentNum"], "committee_id": committee, "ministry_id": ministry,
            "acting": kind in MINISTERS and re.match(_STANDS_IN, title) is not None,
            "faction_id": row["FactionID"] if kind is RoleKind.faction_chair else None,
            "faction_name": row["FactionName"] if kind is RoleKind.faction_chair else None,
            "start_date": start, "end_date": end,
        }
    return read


async def read_roles(client: httpx.AsyncClient) -> RolesRead:
    since = f"KnessetNum ge {FIRST_COVERED_TERM}"
    positions = await read_list(client, "KNS_Position")
    committees = await read_list(client, "KNS_Committee", filter=since)
    rows = await read_list(client, "KNS_PersonToPosition", filter=since, expand="KNS_Person")
    read = place(rows, positions, committees)
    read.corrections += missing({row["Id"] for row in rows}, older=False)
    return read


async def read_older_roles(client: httpx.AsyncClient, members: list[int]) -> RolesRead:
    """What the members did before the covered Knessets. Of others we don't read it."""
    before = f"KnessetNum lt {FIRST_COVERED_TERM}"
    rows: list[dict] = []
    for some in batched(sorted(members), PEOPLE_AT_ONCE):
        them = " or ".join(f"PersonID eq {id_}" for id_ in some)
        rows += await read_list(client, "KNS_PersonToPosition", filter=f"{before} and ({them})", expand="KNS_Person")
    positions = await read_list(client, "KNS_Position")
    first = min((row["KnessetNum"] for row in rows), default=FIRST_COVERED_TERM)
    committees = await read_list(client, "KNS_Committee", filter=f"KnessetNum ge {first} and {before}")
    read = place(rows, positions, committees)
    read.older = True
    read.corrections += missing({row["Id"] for row in rows}, older=True)
    # Most committees had none of our members.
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


async def _write_earlier_service(db: AsyncSession, read: RolesRead) -> None:
    stored = {row.id: row for row in await db.scalars(select(EarlierService))}
    gone = stored.keys() - read.service.keys()
    if len(gone) > MOST_GONE * len(stored):
        raise TooManyGone(f"{len(gone)} of {len(stored)} periods of service are gone from the feed: {sorted(gone)[:10]}")
    for id_, fields in read.service.items():
        if id_ in stored:
            _update(stored[id_], fields)
        else:
            db.add(EarlierService(id=id_, **fields))
    await db.execute(delete(EarlierService).where(EarlierService.id.in_(gone)))


async def write_roles(db: AsyncSession, read: RolesRead) -> dict[str, int]:
    """Make the roles what the feed says: only what changed is written. The caller commits."""
    part = Role.term < FIRST_COVERED_TERM if read.older else Role.term >= FIRST_COVERED_TERM
    stored = {role.id: role for role in await db.scalars(select(Role).where(part))}
    gone = stored.keys() - read.roles.keys()
    if len(gone) > MOST_GONE * len(stored):
        raise TooManyGone(f"{len(gone)} of {len(stored)} roles are gone from the feed: {sorted(gone)[:10]}")

    people = {person.id: person for person in await db.scalars(select(Person))}
    for id_, fields in read.people.items():
        if id_ in people:
            _update(people[id_], fields)
        elif any(role["person_id"] == id_ for role in read.roles.values()):
            db.add(Person(id=id_, **fields))
    committees = {committee.id: committee for committee in await db.scalars(select(Committee))}
    # A parent first.
    for id_, fields in sorted(read.committees.items(), key=lambda c: c[1]["parent_id"] is not None):
        if id_ in committees:
            _update(committees[id_], fields)
        else:
            db.add(Committee(id=id_, **fields))
            if fields["parent_id"] is None:
                await db.flush()
    await _write_ministries(db, read)

    new = changed = 0
    for id_, fields in read.roles.items():
        if id_ not in stored:
            db.add(Role(id=id_, **fields))
            new += 1
        else:
            changed += _update(stored[id_], fields)
    await db.flush()
    if gone:
        await db.execute(delete(Role).where(Role.id.in_(gone)))
    # What nothing refers to any more.
    await db.execute(delete(MinistryId).where(MinistryId.id.not_in(
        select(Role.ministry_id).where(Role.ministry_id.is_not(None)))))
    await db.execute(delete(Ministry).where(Ministry.id.not_in(select(MinistryId.ministry_id))))
    await db.execute(delete(Person).where(~MEMBERS, Person.id.not_in(select(Role.person_id))))
    if read.older:
        await _write_earlier_service(db, read)
    db.add(RoleRead(read_at=datetime.now(timezone.utc), older=read.older))
    return {"roles": len(read.roles), "new": new, "changed": changed, "gone": len(gone)}
