import re
from datetime import date

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import EarlierFaction, EarlierService, Ministry, MinistryId, Person, Role, RoleKind, RoleRead, ServicePeriod
from app.role_history import history, in_government, main_role
from app.role_corrections import CORRECTIONS, SPELLING, missing, spelled
from app.roles import FIRST_NAME, KINDS, POSITIONS, SAME_MINISTRY, SHARED_NAMES, TooManyGone, ministry_key, place, write_roles

from .test_sync import Feed

POSITION_NAMES = [{"Id": id_, "Description": name} for id_, name in (
    (39, "שר"), (40, "סגן שר"), (41, 'יו"ר ועדה'), (42, "חבר ועדה"), (45, "ראש הממשלה"), (50, "סגן ראש הממשלה"),
    (51, 'מ"מ ראש הממשלה'), (57, "שרה"), (66, "חברת ועדה"), (67, 'מ"מ חבר ועדה'), (122, "יושב–ראש הכנסת"), (31, "משנה לראש הממשלה"))]
COMMITTEES = [
    {"Id": 1, "Name": "ועדת הכספים", "KnessetNum": 25, "CommitteeTypeDesc": "ועדה ראשית", "ParentCommitteeID": None},
    {"Id": 2, "Name": "ועדת משנה", "KnessetNum": 25, "CommitteeTypeDesc": "ועדת משנה", "ParentCommitteeID": 1},
    {"Id": 3, "Name": "הוועדה המסדרת", "KnessetNum": 25, "CommitteeTypeDesc": "ועדה מיוחדת", "ParentCommitteeID": None}]
MAN = {"FirstName": "רון", "LastName": "לוי"}


def day(text):
    return f"{text}T00:00:00+02:00"


def row(id_, position, start="2023-01-01", end=None, **more):
    return Feed.role(id_, position, StartDate=day(start), FinishDate=end and day(end), **more)


def minister(id_, duty, start="2023-01-01", end=None, ministry=5, name="משרד האוצר", government=37, position=39, **more):
    return row(id_, position, start, end, DutyDesc=duty, GovMinistryID=ministry, GovMinistryName=name, GovernmentNum=government, **more)


def read(*rows):
    return place(list(rows), POSITION_NAMES, COMMITTEES)


async def shown(db, *rows):
    await write_roles(db, read(*rows))
    await db.commit()
    db.expire_all()
    return history(await db.scalars(select(Role)))


def periods(held):
    return [(h.title, h.start.isoformat(), None if h.runs else h.end.isoformat()) for h in held]


def test_every_kind_has_positions_of_its_own():
    assert set(POSITIONS) == set(RoleKind)
    assert len(KINDS) == sum(map(len, POSITIONS.values()))
    # A name is in one line only.
    lines = [{name, *others} for name, others in SAME_MINISTRY.items()]
    assert len(set().union(*lines)) == sum(map(len, lines)) and not SHARED_NAMES & set().union(*lines)


def test_a_role_of_one_day_is_kept_whatever_its_hours():
    one = row(1, 42, CommitteeID=1) | {"StartDate": "2025-07-20T10:04:00+03:00", "FinishDate": "2025-07-20T00:00:00+03:00"}
    result = read(one)
    assert result.roles[1]["start_date"] == result.roles[1]["end_date"] == date(2025, 7, 20) and not result.left_out


@pytest.mark.parametrize("id_, position, start, end, days", [
    (4077, 39, "1993-05-31T00:00:00+03:00", "1993-09-14T00:00:00+03:00", ("1993-05-31", "1993-09-14")),
    (971, 70, "1999-09-14T00:00:00+03:00", "2001-03-12T00:00:00+02:00", ("1999-09-14", "2001-03-12")),
    (1, 39, "1948-05-14T00:00:00+03:00", "1949-03-10T00:00:00+02:00", ("1948-05-14", "1949-03-10")),
    # Not midnight, so it is a real time.
    (2, 39, "2024-01-01T22:30:00+00:00", "2024-03-01T23:59:00+02:00", ("2024-01-02", "2024-03-01")),
])
def test_a_role_keeps_the_days_the_feed_says(id_, position, start, end, days):
    """For old days the feed often writes midnight with a summer-time offset that Israel didn't use then."""
    of_a_minister = {"GovMinistryID": 5, "GovMinistryName": "משרד האוצר"} if position == 39 else {}
    role = read(row(id_, position, **of_a_minister) | {"StartDate": start, "FinishDate": end}).roles[id_]
    assert (str(role["start_date"]), str(role["end_date"])) == days


def test_service_before_the_covered_knessets_keeps_its_days():
    service = read(row(1, 43) | {"StartDate": "1977-06-13T00:00:00+03:00", "FinishDate": "1981-07-20T00:00:00+03:00"}).service[1]
    assert (str(service["start_date"]), str(service["end_date"])) == ("1977-06-13", "1981-07-20")


def test_what_cannot_be_placed_is_left_out_and_named():
    result = read(
        row(1, 42, "2025-07-20", "2025-07-19", CommitteeID=1), row(2, 999), row(3, 42, CommitteeID=77, CommitteeName="אחרת"),
        minister(4, "שר", ministry=None, name=None), row(5, 42, CommitteeID=1))
    assert list(result.roles) == [5]
    assert [text.split(",")[0] for text in result.left_out] == ["row 1", "row 2", "row 3", "row 4"]


def test_titles():
    titles = {
        "שר האוצר": minister(1, "שר האוצר "),
        "שר בלי תיק": minister(2, "שר", ministry=9, name="בלי תיק"),
        "מילוי מקום בוועדה": row(3, 67, CommitteeID=1, DutyDesc="ממלא מקום חבר ועדה המשותפת של"),
        "סגן ראש הממשלה": minister(5, "סדן ראש הממשלה", position=50),
        "המשנה לראש הממשלה": minister(6, "המשנה לראש הממשלה", position=31),
        "משנה לראש הממשלה": minister(18, None, position=31),
        "המשנה לראש הממשלה והשר לפיתוח הנגב": minister(19, "המשנה לראש הממשלה והשר לפיתוח הנגב "),
        "סגן ראש הממשלה ושר הפנים": minister(20, "סגן ראש הממשלה ושר הפנים"),
        "ממלא מקום המשנה לראש הממשלה": minister(21, "ממלא מקום המשנה לראש הממשלה"),
        # Never as an ordinary prime minister.
        "ראש הממשלה בפועל": minister(22, "ראש הממשלה בפועל", position=45),
        "סגן יושבת-ראש הכנסת": row(23, 70, DutyDesc="סגן יושבת-ראש הכנסת"),
        "ממלא מקום שר האוצר": minister(7, "ממלא מקום שר האוצר"),
        "ממלא מקום ראש הממשלה": minister(8, "ממלא מקום ראש הממשלה", position=51),
        "ממלאת מקום ראש הממשלה": minister(15, "ממלאת מקום  ראש הממשלה ", position=51),
        "מילוי מקום של ראש הממשלה": minister(16, None, position=51),
        "סגן שרת החינוך": minister(17, "סגן שרת החינוך ", position=40),
        "יושב-ראש הכנסת": row(9, 122, DutyDesc="יושב-ראש הכנסת"),
        "סגן שר": minister(10, "משהו אחר", position=40),
        "שר הבריאות": minister(11, "שר משרד הבריאות"),
        "ממלאת מקום שרת החינוך": minister(12, "ממלאת מקום שרת משרד החינוך"),
        "שר במשרד האוצר": minister(13, "שר במשרד האוצר"),
        "שר נוסף במשרד המשפטים": minister(14, "שר נוסף במשרד המשפטים"),
    }
    result = read(*titles.values())
    assert [r["title"] for r in result.roles.values()] == list(titles)
    assert [id_ for id_, r in result.roles.items() if r["acting"]] == [21, 22, 7, 12]  # the prime minister's stand-in is an office
    assert [text.split(",")[0] for text in result.odd_titles] == ["row 5", "row 10", "row 11", "row 12"]
    assert result.roles[2]["ministry_id"] is None


async def test_a_minister_who_goes_on_in_the_next_knesset_has_one_period(db):
    held = await shown(
        db, minister(1, "שר האוצר", "2023-01-01", "2026-11-10"), minister(2, "שר האוצר", "2026-11-10", "2026-12-10", KnessetNum=26),
        minister(3, "שר האוצר", "2026-12-10", ministry=6, government=38, KnessetNum=26),
        row(4, 42, "2023-01-01", "2026-11-10", CommitteeID=1))
    assert periods(held) == [
        ("שר האוצר", "2026-12-10", None), ("שר האוצר", "2023-01-01", "2026-12-10"), ("חבר ועדה", "2023-01-01", "2026-11-10")]
    assert held[0].ministry.id == held[1].ministry.id


async def test_acting_and_then_full_are_two_roles_and_acting_comes_after(db):
    held = await shown(
        db, minister(1, "ממלא מקום שר האוצר", "2025-07-29", "2025-11-24"), minister(2, "שר האוצר", "2025-11-24", "2026-01-01"),
        minister(3, "ממלא מקום שר הפנים", "2026-02-01", ministry=7, name="משרד הפנים"))
    assert [h.title for h in held] == ["שר האוצר", "ממלא מקום שר הפנים", "ממלא מקום שר האוצר"]
    assert main_role(held).title == "ממלא מקום שר הפנים"


async def test_a_prime_minister_is_shown_once_with_their_ministries(db):
    held = await shown(
        db, minister(1, "ראש הממשלה", position=45, ministry=1, name="משרד ראש הממשלה"), minister(2, "ראש הממשלה", ministry=1, name="משרד ראש הממשלה"),
        minister(3, "שר הפנים", ministry=7, name="משרד הפנים"))
    assert [h.title for h in held] == ["ראש הממשלה", "שר הפנים"] and in_government(held)


async def test_a_chair_is_not_also_shown_as_a_member(db):
    held = await shown(
        db, row(1, 42, "2023-01-01", "2024-12-31", CommitteeID=1), row(2, 41, "2023-06-01", "2023-08-01", CommitteeID=1),
        row(3, 42, "2023-06-01", "2023-08-01", CommitteeID=2), row(4, 42, "2023-01-01", "2023-02-01", CommitteeID=3))
    assert [(h.title, h.committee.id, h.start.isoformat(), h.end.isoformat()) for h in held] == [
        ('יו"ר ועדה', 1, "2023-06-01", "2023-08-01"),
        ("חבר ועדה", 1, "2023-08-01", "2024-12-31"), ("חבר ועדה", 1, "2023-01-01", "2023-06-01"),
        ("חבר ועדה", 3, "2023-01-01", "2023-02-01"), ("חבר ועדה", 2, "2023-06-01", "2023-08-01")]
    assert main_role(held) is None


def test_a_deputy_minister_or_a_member_of_a_committee_is_not_in_the_government():
    assert not in_government([])
    assert ministry_key(1, "המשרד לביטחון לאומי") == ministry_key(1, "המשרד לביטחון פנים") != ministry_key(1, "משרד הביטחון")
    assert ministry_key(1, "משרד ירושלים ומסורת ישראל") != ministry_key(1, "משרד ירושלים ומורשת") == ministry_key(1, "משרד המורשת")
    assert len({ministry_key(1, n) for n in ("משרד העבודה", "משרד העבודה והרווחה", "המשרד לקידום מעמד האישה", "המשרד לשוויון חברתי")}) == 4


async def test_a_deputy_minister(db):
    held = await shown(db, minister(1, "סגן שר במשרד האוצר", position=40))
    assert not in_government(held) and main_role(held).title == "סגן שר במשרד האוצר"


async def test_ministries_keep_our_id_and_take_the_latest_name(db):
    old = minister(1, "השר לביטחון לאומי", end="2026-12-10", ministry=5, name="המשרד לביטחון לאומי")
    await write_roles(db, read(old))
    ours = (await db.scalars(select(Ministry))).one()
    id_ = ours.id
    await write_roles(db, read(old, minister(2, "השר לביטחון פנים", "2026-12-10", ministry=6, name="המשרד לביטחון פנים", government=38)))
    ours = (await db.scalars(select(Ministry))).one()
    assert (ours.id, ours.name) == (id_, "המשרד לביטחון פנים")
    assert {m.name for m in await db.scalars(select(MinistryId))} == {"המשרד לביטחון לאומי", "המשרד לביטחון פנים"}


async def test_the_minister_who_links_to_the_knesset_has_no_ministry_to_show(client, db):
    held = await shown(db, minister(1, "השר המקשר בין הממשלה לבין הכנסת", ministry=8, name="משרד הקשר בין הממשלה לכנסת"))
    assert held[0].ministry is None
    assert (await client.get(f"/api/ministries/{(await db.scalars(select(Ministry))).one().id}")).status_code == 404


async def test_only_what_changed_is_written_and_many_gone_at_once_stop_it(db):
    rows = [row(n, 42, f"2023-01-{n % 28 + 1:02}", "2024-01-01", CommitteeID=1) for n in range(1, 101)]
    assert (await write_roles(db, read(*rows)))["new"] == 100
    await db.commit()
    assert await write_roles(db, read(*rows)) == {"roles": 100, "new": 0, "changed": 0, "gone": 0}
    rows[5] |= {"FinishDate": day("2025-01-01")}
    assert await write_roles(db, read(*rows[2:])) == {"roles": 98, "new": 0, "changed": 1, "gone": 2}
    await db.commit()
    with pytest.raises(TooManyGone, match="3 of 98"):
        await write_roles(db, read(*rows[5:]))
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Role)) == 98


async def test_a_committee_page(client, db):
    db.add(Person(id=1, first_name="דנה", last_name="כהן", service=[ServicePeriod(start_date=date(2022, 11, 15), end_date=date.max)]))
    await db.commit()
    await write_roles(db, read(
        row(1, 66, CommitteeID=1), row(2, 41, CommitteeID=1, PersonID=2, KNS_Person=MAN),
        row(3, 42, "2023-01-01", "2023-05-01", CommitteeID=2, PersonID=2, KNS_Person=MAN)))
    await db.commit()
    page = (await client.get("/api/committees/1")).json()
    assert [(h["name"], h["title"], h["is_member"]) for h in page["holders"]] == [("רון לוי", 'יו"ר ועדה', False), ("דנה כהן", "חברת ועדה", True)]
    assert page["subcommittees"] == [{"id": 2, "name": "ועדת משנה"}]
    assert (await client.get("/api/committees/2")).json()["parent"] == {"id": 1, "name": "ועדת הכספים"}
    assert (await client.get("/api/committees")).json() == [{"id": 1, "name": "ועדת הכספים"}]
    assert (await client.get("/api/committees/99")).status_code == 404
    member = (await client.get("/api/legislators")).json()[0]
    assert (member["role"], member["in_government"], member["committees"]) == (None, False, [1])


async def test_a_member_of_a_subcommittee_who_is_not_on_its_parent(client, db):
    db.add(Person(id=1, first_name="דנה", last_name="כהן", service=[ServicePeriod(start_date=date(2022, 11, 15), end_date=date.max)]))
    await db.commit()
    await write_roles(db, read(row(1, 66, CommitteeID=2)))
    await db.commit()
    db.expunge_all()  # as in a real request, where nothing was loaded before
    answer = await client.get("/api/legislators/1")
    assert answer.status_code == 200
    assert answer.json()["roles"][0]["committee"] == {"id": 2, "name": "ועדת משנה", "parent": "ועדת הכספים"}


async def test_a_role_with_a_ministry_to_show_comes_first(db):
    held = await shown(
        db, minister(1, "שרת התיירות", "2026-12-10", ministry=7, name="משרד התיירות"),
        minister(2, "השרה המקשרת בין הממשלה לבין הכנסת", "2026-12-14", ministry=8, name="השרה המקשרת בין הממשלה לכנסת"),
        minister(3, "ממלאת מקום שר הפנים", "2026-12-15", ministry=9, name="משרד הפנים"))
    assert [h.title for h in held] == ["שרת התיירות", "השרה המקשרת בין הממשלה לבין הכנסת", "ממלאת מקום שר הפנים"]
    assert main_role(held).title == "שרת התיירות"


async def in_the_list(client, db, *rows):
    db.add(Person(id=1, first_name="דנה", last_name="כהן", service=[ServicePeriod(start_date=date(2022, 11, 15), end_date=date.max)]))
    await db.commit()
    await write_roles(db, read(*rows))
    await db.commit()
    return (await client.get("/api/legislators")).json()[0]


async def test_the_list_has_every_title_in_the_government(client, db):
    member = await in_the_list(
        client, db, minister(1, "ראש הממשלה", position=45, ministry=1, name="משרד ראש הממשלה"),
        minister(2, "ראש הממשלה", ministry=1, name="משרד ראש הממשלה"), minister(3, "השר לשירותי דת", ministry=2, name="המשרד לשירותי דת"),
        minister(4, "שר הפנים", ministry=3, name="משרד הפנים"), minister(5, "שר האוצר", end="2024-01-01"), row(6, 42, CommitteeID=1))
    assert member["government_titles"] == ["ראש הממשלה", "השר לשירותי דת", "שר הפנים"] and member["in_government"]


async def test_the_list_names_deputies_and_keeps_the_main_role_of_others(client, db):
    member = await in_the_list(client, db, minister(1, "סגן שר במשרד הפנים", position=40), row(2, 41, CommitteeID=1))
    assert member["government_titles"] == ["סגן שר במשרד הפנים"]
    assert member["role"]["kind"] == "deputy_minister" and not member["in_government"]


@pytest.mark.parametrize("missing", [0, 1, 2])
async def test_ministers_without_a_page_are_named(client, db, missing):
    ron = {"PersonID": 2, "KNS_Person": MAN}
    noa = {"PersonID": 3, "KNS_Person": {"FirstName": "נועה", "LastName": "אור"}}
    rows = [
        minister(1, "שרת האוצר"),
        # Neither a deputy, nor a minister of the past, nor someone on a committee.
        minister(2, "סגן שר במשרד הפנים", position=40, PersonID=4, KNS_Person=MAN),
        minister(3, "שר הפנים", end="2024-01-01", PersonID=5, KNS_Person=MAN), row(4, 42, CommitteeID=1, PersonID=6, KNS_Person=MAN)]
    if missing:
        rows += [minister(5, "השר המקשר בין הממשלה לבין הכנסת", ministry=8, name="משרד הקשר בין הממשלה לכנסת", **ron),
                 minister(6, "שר העלייה", ministry=9, name="משרד העלייה", **ron)]
    if missing == 2:
        rows.append(minister(7, "שרת התרבות", ministry=10, name="משרד התרבות", **noa))
    await in_the_list(client, db, *rows)
    noa_out, ron_out = {"id": None, "name": "נועה אור", "titles": ["שרת התרבות"]}, {"id": None, "name": "רון לוי", "titles": ["שר העלייה", "השר המקשר בין הממשלה לבין הכנסת"]}
    assert (await client.get("/api/government/without-a-page")).json() == [[], [ron_out], [noa_out, ron_out]][missing]


async def test_a_role_from_before_the_first_day_we_have(client, db):
    db.add(Person(id=1, first_name="דנה", last_name="כהן", service=[ServicePeriod(start_date=date(2022, 11, 15), end_date=date.max)]))
    await db.commit()
    await write_roles(db, read(
        minister(1, "ראש הממשלה", "2022-11-15", "2022-12-29", government=36, position=45),
        minister(2, "שר האוצר", "2022-12-29", "2023-01-05"), minister(3, "שר האוצר", "2022-11-16", "2022-12-29", government=36),
        # A committee of the new Knesset really starts then.
        row(4, 42, "2022-11-15", "2022-12-29", CommitteeID=1)))
    await db.commit()
    roles = (await client.get("/api/legislators/1")).json()["roles"]
    assert {(r["title"], r["start"]): r["maybe_earlier"] for r in roles} == {
        ("ראש הממשלה", "2022-11-15"): True, ("שר האוצר", "2022-12-29"): False,
        ("שר האוצר", "2022-11-16"): False, ("חבר ועדה", "2022-11-15"): False}
    ministry = next(r["ministry"]["id"] for r in roles if r["ministry"])
    holders = (await client.get(f"/api/ministries/{ministry}")).json()["holders"]
    assert [(h["title"], h["maybe_earlier"]) for h in holders if h["maybe_earlier"]] == [("ראש הממשלה", True)]
    assert len(holders) == 3


async def test_a_ministry_has_the_name_of_that_government(client, db):
    """As in 2025: three ministries that the next government calls something else."""
    then = {"start": "2025-01-05", "end": "2025-06-30", "KNS_Person": MAN}
    now = {"start": "2026-12-10", "government": 38, "PersonID": 2}
    member = await in_the_list(
        client, db,
        minister(1, "ממלא מקום השר לביטחון לאומי", ministry=11, name="המשרד לביטחון לאומי", **then),
        minister(2, "ממלא מקום שר הרווחה והביטחון החברתי", ministry=12, name="משרד הרווחה והביטחון החברתי", **then),
        minister(3, "ממלא מקום שר המורשת", ministry=13, name="משרד המורשת", **then),
        minister(4, "שרת הביטחון לאומי", start="2025-07-01", ministry=11, name="המשרד לביטחון לאומי"),
        minister(5, "השר לביטחון פנים", ministry=21, name="המשרד לביטחון פנים", **now),
        minister(6, "שר העבודה והרווחה", ministry=22, name="משרד העבודה והרווחה", **now),
        minister(7, "שר המורשת", ministry=23, name="משרד המורשת, החוסן הלאומי והלכידות החברתית", **now))
    assert member["role"]["at"] == "המשרד לביטחון לאומי"
    acting = [r["ministry"] for r in (await client.get("/api/legislators/1")).json()["roles"] if r["acting"]]
    assert {m["name"] for m in acting} == {"המשרד לביטחון לאומי", "משרד הרווחה והביטחון החברתי", "משרד המורשת"}
    # Its own page has the latest name, and both governments.
    pages = [(await client.get(f"/api/ministries/{m['id']}")).json() for m in acting]
    assert {p["name"] for p in pages} == {"המשרד לביטחון פנים", "משרד העבודה והרווחה", "משרד המורשת, החוסן הלאומי והלכידות החברתית"}
    assert all({h["government"] for h in p["holders"]} == {37, 38} for p in pages)


async def test_a_ministry_that_changes_its_id_or_name_within_a_government_is_one_period(db):
    held = await shown(
        db, minister(1, "שר האנרגיה", "2023-01-01", "2024-01-01", ministry=11, name="משרד האנרגיה"),
        minister(2, "שר האנרגיה", "2024-01-01", ministry=12, name="משרד האנרגיה והתשתיות"))
    assert periods(held) == [("שר האנרגיה", "2023-01-01", None)] and held[0].ministry_name == "משרד האנרגיה והתשתיות"


async def test_a_ministry_whose_field_moved(client, db):
    await write_roles(db, read(
        minister(1, "שר העבודה", end="2026-12-10", ministry=11, name="משרד העבודה"),
        minister(2, "שר העבודה והרווחה", ministry=12, name="משרד העבודה והרווחה"), minister(3, "שר האוצר")))
    await db.commit()
    ours = {m.name: m.id for m in await db.scalars(select(Ministry))}
    moved = {name: (await client.get(f"/api/ministries/{id_}")).json()["field_moved_to"] for name, id_ in ours.items()}
    assert moved == {"משרד העבודה": {"id": ours["משרד העבודה והרווחה"], "name": "משרד העבודה והרווחה"}, "משרד העבודה והרווחה": None, "משרד האוצר": None}


OLD = [{"Id": 90, "Name": "ועדת המים", "KnessetNum": 24, "CommitteeTypeDesc": "ועדה ראשית", "ParentCommitteeID": None}]


def older(*rows):
    result = place([r | {"KnessetNum": r["KnessetNum"] if r["KnessetNum"] < 25 else 24} for r in rows], POSITION_NAMES, OLD)
    result.older = True
    return result


async def rows_of(db):
    db.expire_all()
    return {r.id: (r.title, r.term, r.start_date, r.end_date, r.ministry_id) for r in await db.scalars(select(Role))}


async def test_the_two_reads_never_touch_each_other(db):
    now = [row(n, 42, CommitteeID=1) for n in range(1, 101)]
    past = [row(n, 42, "2021-05-01", "2022-01-01", CommitteeID=90) for n in range(201, 301)]
    await write_roles(db, read(*now))
    assert await write_roles(db, older(*past)) == {"roles": 100, "new": 100, "changed": 0, "gone": 0}
    await db.commit()
    everything = await rows_of(db)
    for part in (read(*now), older(*past)):
        assert await write_roles(db, part) == {"roles": 100, "new": 0, "changed": 0, "gone": 0}
        assert await rows_of(db) == everything
    # What is gone is counted and deleted within one part.
    assert (await write_roles(db, read(*now[1:])))["gone"] == 1
    assert await rows_of(db) == {id_: r for id_, r in everything.items() if id_ != 1}
    for part in (read(*now[4:]), older(*past[3:])):
        with pytest.raises(TooManyGone):
            await write_roles(db, part)


async def test_a_role_that_ran_into_the_25th_has_its_real_start_on_both_pages(client, db):
    await in_the_list(
        client, db, minister(1, "שר האוצר", "2022-11-15", "2022-12-29", government=36),
        minister(2, "שר האוצר", "2022-11-15", "2022-12-29", government=36, PersonID=2, KNS_Person=MAN))
    await write_roles(db, older(
        minister(11, "שר האוצר", "2021-06-13", "2022-11-15", government=36), minister(12, "שר האוצר", "2015-05-14", "2016-01-01", government=34),
        minister(13, "שר התחבורה", "2015-05-14", "2016-01-01", ministry=70, name="משרד התחבורה", government=34),
        row(14, 41, "2021-06-13", "2022-11-15", CommitteeID=90)))
    await db.commit()
    roles = (await client.get("/api/legislators/1")).json()["roles"]
    found = {(r["title"], r["start"]): (r["older"], r["maybe_earlier"], (r["ministry"] or r["committee"])["id"] is not None) for r in roles}
    assert found == {
        ("שר האוצר", "2021-06-13"): (False, False, True), ("שר האוצר", "2015-05-14"): (True, False, True),
        ("שר התחבורה", "2015-05-14"): (True, False, False), ('יו"ר ועדה', "2021-06-13"): (True, False, False)}
    ours = next(r["ministry"]["id"] for r in roles if r["title"] == "שר האוצר")
    holders = (await client.get(f"/api/ministries/{ours}")).json()["holders"]
    # The other one was never a member, so we don't know.
    assert {(h["name"], h["start"], h["maybe_earlier"]) for h in holders} == {
        ("דנה כהן", "2021-06-13", False), ("רון לוי", "2022-11-15", True)}
    transport = (await db.scalars(select(Ministry).where(Ministry.name == "משרד התחבורה"))).one()
    for path in ("/api/committees/90", f"/api/ministries/{transport.id}"):
        assert (await client.get(path)).status_code == 404


async def test_an_earlier_name_of_a_ministry_never_replaces_a_later_one(db):
    await write_roles(db, read(minister(1, "השר לביטחון פנים", name="המשרד לביטחון פנים")))
    await write_roles(db, older(minister(2, "השר לביטחון הפנים", "2016-01-01", "2017-01-01", ministry=70, name="המשרד לביטחון הפנים", government=34)))
    assert [m.name for m in await db.scalars(select(Ministry))] == ["המשרד לביטחון פנים"]


def test_a_deputy_of_the_minister():
    result = read(minister(1, "סגן השר לשירותי דת", position=40), minister(2, "סגנית השרה להגנת הסביבה", position=40))
    assert [r["title"] for r in result.roles.values()] == ["סגן השר לשירותי דת", "סגנית השרה להגנת הסביבה"] and not result.odd_titles


async def test_the_chair_of_a_faction_we_know_only_by_its_name(client, db):
    await in_the_list(client, db, row(1, 42, CommitteeID=1))
    chair = place([row(9, 48, "2020-01-01", "2021-01-01", FactionID=903, FactionName="סיעה ישנה", KnessetNum=23)], [{"Id": 48, "Description": 'יו"ר סיעה'}], [])
    chair.older = True
    await write_roles(db, chair)
    await db.commit()
    roles = (await client.get("/api/legislators/1")).json()["roles"]
    assert [r["faction"] for r in roles if r["kind"] == "faction_chair"] == ["סיעה ישנה"]


async def test_earlier_service_is_joined_for_the_page_and_never_counts_for_votes(client, db):
    await in_the_list(client, db, row(1, 42, CommitteeID=1))
    levin = [(18, "2009-02-24", "2013-02-05"), (19, "2013-02-05", "2015-03-31"), (24, "2015-03-31", "2022-11-15")]
    service = [row(100 + term, 43, start, end, KnessetNum=term) for term, start, end in levin]
    before = (await client.get("/api/legislators/1")).json()
    assert before["service"] == [{"start": "2022-11-15", "end": None}] and before["older_checked_on"] is None
    await write_roles(db, older(*service))
    await db.commit()
    after = (await client.get("/api/legislators/1")).json()
    assert after["service"] == [{"start": "2009-02-24", "end": None}] and after["older_checked_on"]
    assert (await db.scalars(select(ServicePeriod.start_date))).all() == [date(2022, 11, 15)]
    # Someone who was away: two periods.
    await write_roles(db, older(*[r for n in range(60) for r in [row(200 + n, 43, "2009-02-24", "2013-02-05")]], *service))
    await db.commit()
    with pytest.raises(TooManyGone, match="periods of service"):
        await write_roles(db, older(service[0]))


async def test_a_member_who_was_away_has_two_periods(client, db):
    await in_the_list(client, db, row(1, 42, CommitteeID=1))
    await write_roles(db, older(row(101, 61, "2015-03-31", "2019-04-30")))
    await db.commit()
    assert (await client.get("/api/legislators/1")).json()["service"] == [
        {"start": "2015-03-31", "end": "2019-04-30"}, {"start": "2022-11-15", "end": None}]


async def test_a_temporary_role_says_so_and_stays_apart(db):
    names = [*POSITION_NAMES, {"Id": 70, "Description": "סגן יושב-ראש הכנסת"}]
    rows = [row(1, 70, "2022-03-01", "2022-11-15", DutyDesc='סגן יו"ר זמני ', KNS_Person=MAN), row(2, 70, "2022-11-15", "2023-01-01", KNS_Person=MAN)]
    result = place(rows, names, [])
    assert [r["title"] for r in result.roles.values()] == ["סגן יושב-ראש הכנסת (זמני)", "סגן יושב-ראש הכנסת"]
    assert len(result.odd_titles) == 1 and "(זמני)" in result.odd_titles[0]
    await write_roles(db, result)
    await db.commit()
    assert periods(history(await db.scalars(select(Role)))) == [
        ("סגן יושב-ראש הכנסת", "2022-11-15", "2023-01-01"), ("סגן יושב-ראש הכנסת (זמני)", "2022-03-01", "2022-11-15")]


async def test_gaps_between_ministers(client, db):
    def one(id_, title, start, end, **more):
        return minister(id_, title, start, end, PersonID=id_, KNS_Person=MAN, **more)
    await write_roles(db, read(
        one(1, "שר האוצר", "2023-01-01", "2023-06-01"), one(2, "שר האוצר", "2023-06-08", "2024-01-01"),  # a week isn't a gap
        one(3, "ממלא מקום שר האוצר", "2024-01-01", "2024-03-01"),  # acting ones cover it
        one(4, "סגן שר במשרד האוצר", "2024-01-01", "2025-06-01", position=40),  # deputies don't
        one(5, "שר האוצר", "2024-03-09", "2024-12-01"), one(6, "שר נוסף במשרד האוצר", "2024-04-01", "2025-01-01"),
        one(7, "שר האוצר", "2025-02-01", None)))
    await db.commit()
    page = (await client.get(f"/api/ministries/{(await db.scalars(select(Ministry))).one().id}")).json()
    assert page["gaps"] == [
        {"start": "2024-03-01", "end": "2024-03-09", "at_the_latest": False}, {"start": "2025-01-01", "end": "2025-02-01", "at_the_latest": False}]


async def test_a_name_that_several_ministries_had_joins_nothing(client, db):
    strategic = [minister(1, "השר לנושאים אסטרטגיים", ministry=31, name="המשרד לנושאים אסטרטגיים", government=31, start="2007-01-01", end="2008-01-01"),
                 minister(2, "השר לנושאים אסטרטגיים", ministry=32, name="המשרד לנושאים אסטרטגיים", government=32, start="2009-04-01", end="2013-01-01")]
    information = minister(3, "שר ההסברה", ministry=34, name="משרד ההסברה", government=34, start="2016-01-01", end="2017-01-01")
    await write_roles(db, read(
        minister(4, "השר לעניינים אסטרטגיים", ministry=37, name="המשרד לעניינים אסטרטגיים"),
        minister(5, "השר לנושאים אסטרטגיים והסברה", ministry=36, name="המשרד לנושאים אסטרטגיים והסברה", government=36),
        minister(6, "שרת ההסברה", ministry=38, name="משרד ההסברה")))
    await write_roles(db, older(*strategic, information))
    await db.commit()
    ids = {i.id: i.ministry_id for i in await db.scalars(select(MinistryId))}
    assert len(ids) == len(set(ids.values())) == 6
    # A second read keeps each.
    await write_roles(db, older(*strategic, information))
    await db.commit()
    db.expire_all()
    assert {i.id: i.ministry_id for i in await db.scalars(select(MinistryId))} == ids


@pytest.mark.parametrize("old, now", [
    ("המשרד לאזרחים ותיקים", "המשרד לשוויון חברתי"), ("המשרד לירושלים והתפוצות", "משרד התפוצות והמאבק באנטישמיות"),
    ("משרד ההסברה והתפוצות", "משרד התפוצות"), ("משרד ההתיישבות", "משרד ההתיישבות והמשימות הלאומיות"),
    ("משרד הכלכלה", "משרד הכלכלה והתעשייה"), ("משרד המדע", "משרד החדשנות, המדע והטכנולוגיה"),
    ("משרד המדע והטכנולוגיה", "משרד החדשנות, המדע והטכנולוגיה"), ("משרד המדע, הטכנולוגיה והחלל", "משרד החדשנות, המדע והטכנולוגיה"),
    ("משרד הרווחה והשירותים החברתיים", "משרד העבודה והרווחה"), ("משרד העבודה, הרווחה והשירותים החברתיים", "משרד העבודה והרווחה"),
    ("המשרד לקליטת עלייה", "משרד העלייה, הקליטה והתפוצות"), ("משרד החינוך והתרבות", "משרד החינוך"),
    ("משרד החינוך, התרבות והספורט", "משרד החינוך"), ("משרד התחבורה", "משרד התחבורה והבטיחות בדרכים"),
    ("משרד התחבורה, התשתיות הלאומיות והבטיחות בדרכים", "משרד התחבורה והבטיחות בדרכים"), ("משרד התשתיות הלאומיות", "משרד האנרגיה והתשתיות"),
])
def test_an_old_name_of_a_ministry(old, now):
    assert ministry_key(1, old) == ministry_key(2, now)


def test_old_ministries_that_stay_apart():
    apart = ["המשרד להגנת העורף", "משרד הדיגיטל הלאומי", "משרד ההשכלה הגבוהה והמשלימה", "המשרד לענייני דתות", "משרד ראש הממשלה החלופי",
             "המשרד לשירותי דת", "משרד ראש הממשלה", "משרד הביטחון", "משרד העבודה", "משרד התרבות והספורט", "משרד ירושלים ומסורת ישראל"]
    assert len({ministry_key(1, name) for name in apart}) == len(apart)
    assert ministry_key(1, "משרד העבודה") != ministry_key(1, "משרד העבודה, הרווחה והשירותים החברתיים")


async def test_two_stored_ministries_become_one_and_the_page_keeps_its_address(db, monkeypatch):
    old = minister(1, "שר הכלכלה", "2014-01-01", "2015-01-01", ministry=9, name="משרד הכלכלה", government=33)
    now = minister(2, "שר הכלכלה והתעשייה", ministry=50, name="משרד הכלכלה והתעשייה")
    with monkeypatch.context() as before:
        before.delitem(FIRST_NAME, "הכלכלה")
        await write_roles(db, read(now))
        await write_roles(db, older(old))
        await db.commit()
        page = (await db.scalars(select(MinistryId.ministry_id).where(MinistryId.id == 50))).one()
        assert await db.scalar(select(func.count(Ministry.id))) == 2
    db.expire_all()
    await write_roles(db, older(old))
    await db.commit()
    db.expire_all()
    assert [(m.id, m.name) for m in await db.scalars(select(Ministry))] == [(page, "משרד הכלכלה והתעשייה")]


def closed(id_, **changes):
    known = CORRECTIONS[id_]
    fields = {"start": known.start.isoformat(), "end": known.end.isoformat(), "PersonID": known.person_id, "duty": known.title,
              "ministry": known.ministry_id or 5} | changes
    return minister(id_, fields.pop("duty"), fields.pop("start"), fields.pop("end"), **{"government": 36, **fields})


def test_roles_of_closed_ministries_end_with_them():
    result = read(*map(closed, (24216, 24217, 30321, 30343)), minister(1, "שר האוצר"))
    assert {id_: r["end_date"] for id_, r in result.roles.items()} == {24216: date(2021, 8, 3), 24217: date(2021, 8, 3), 1: date.max}
    assert len(result.corrections) == 4 and not any("LOOK AGAIN" in line for line in result.corrections)
    assert all("vote record" in line and "http" in line for line in result.corrections)
    assert not missing(CORRECTIONS, older=True) and not missing(CORRECTIONS, older=False)
    assert {"row 30321", "row 30343"} <= {line.split(":")[0] for line in missing([], older=False)}


def test_a_corrected_row_that_changed_in_the_feed():
    result = read(closed(24216, end="2021-07-20"), closed(30321, end="2022-12-30"), closed(30343, duty="שרת האנרגיה"))
    # An earlier end is the feed's. Another title is not the one we know to be wrong.
    assert {id_: r["end_date"] for id_, r in result.roles.items()} == {24216: date(2021, 7, 20), 30343: date(2022, 12, 29)}
    assert sum("LOOK AGAIN" in line for line in result.corrections) == 3


async def test_an_acting_minister_who_ended_by_a_day_we_know_only_as_the_latest(client, db):
    health = {"ministry": 7, "name": "משרד הבריאות", "government": 37}
    acting = minister(32366, "ממלא מקום שר הבריאות", "2025-07-29", "2025-11-24", PersonID=CORRECTIONS[32366].person_id, **health)
    before, after = minister(1, "שר הבריאות", "2023-10-12", "2025-07-20", **health), minister(2, "שר הבריאות", "2025-11-24", **health)
    result = read(before, acting, after)
    assert "ends on 2025-10-20 at the latest" in result.corrections[0]
    await write_roles(db, result)
    await db.commit()
    page = (await client.get(f"/api/ministries/{(await db.scalars(select(Ministry))).one().id}")).json()
    assert [(h["end"], h["at_the_latest"]) for h in page["holders"]] == [(None, False), ("2025-10-20", True), ("2025-07-20", False)]
    assert page["gaps"] == [{"start": "2025-07-20", "end": "2025-07-29", "at_the_latest": False},
                            {"start": "2025-10-20", "end": "2025-11-24", "at_the_latest": True}]
    # If the feed gives an earlier end, that is the day.
    sooner = read(before, {**acting, "FinishDate": "2025-10-01T00:00:00+03:00"}, after)
    assert "LOOK AGAIN" in sooner.corrections[0] and "at the latest" not in sooner.corrections[0]
    await write_roles(db, sooner)
    assert not any(h.at_the_latest for h in history(await db.scalars(select(Role))))


@pytest.mark.parametrize("wrong, right", SPELLING)
def test_a_spelling_mistake_of_the_feed(wrong, right):
    assert spelled(wrong) == spelled(right) == right


async def test_an_alternate_prime_minister_has_one_role_under_one_name(db):
    names = [*POSITION_NAMES, {"Id": 73, "Description": "ראש הממשלה החילופי"}]
    office = {"GovMinistryID": 535, "GovMinistryName": "משרד ראש הממשלה החלופי", "GovernmentNum": 35, "KNS_Person": MAN}
    read_now = place([row(1, 73, "2020-05-17", "2021-04-06", DutyDesc="ראש הממשלה החליפי", **office),
                      row(2, 73, "2021-04-06", "2021-06-13", DutyDesc="ראש הממשלה החילופי", **office)], names, [])
    assert not read_now.odd_titles
    await write_roles(db, read_now)
    assert periods(history(await db.scalars(select(Role)))) == [("ראש הממשלה החלופי", "2020-05-17", "2021-06-13")]


def test_an_acting_minister_whose_two_rows_end_by_one_day():
    result = read(*(closed(id_, government=35) for id_ in (23505, 23692, 23713)))
    assert {id_: r["end_date"] for id_, r in result.roles.items()} == {23505: date(2021, 4, 1), 23713: date(2021, 4, 12)}
    assert all("gov.il/he/pages/gov35" in line and "at the latest" not in line for line in result.corrections)


def test_a_stand_in_that_started_later_and_one_that_ended_later_than_the_feed_says():
    result = read(closed(23503, government=35), closed(23721, government=35), closed(30176))
    assert {id_: (str(r["start_date"]), str(r["end_date"])) for id_, r in result.roles.items()} == {
        23503: ("2021-01-08", "2021-03-27"), 30176: ("2022-05-15", "2022-08-15")}
    assert not any("LOOK AGAIN" in line for line in result.corrections)
    # When the feed changes the row, it isn't made longer any more.
    changed = read(closed(30176, end="2022-07-01"))
    assert changed.roles[30176]["end_date"] == date(2022, 7, 1) and "LOOK AGAIN" in changed.corrections[0]


async def test_a_role_in_the_wrong_ministry_or_government(db):
    result = read(closed(21260, name="משרד החינוך והתרבות") | {"GovernmentNum": 21}, closed(21262, name="משרד ירושלים ומורשת"),
                  closed(22241, name="משרד האנרגיה"))
    assert result.roles[21260]["government"] == 34 and not any("LOOK AGAIN" in line for line in result.corrections)
    assert {id_: name for id_, (name, _) in result.ministries.items()} == {
        1001: "משרד החינוך", 579: "המשרד לירושלים והתפוצות", 1203: "משרד האנרגיה"}
    await write_roles(db, result)
    held = {h.title: h.ministry_name for h in history(await db.scalars(select(Role)))}
    assert held == {"ממלא מקום שר החינוך": "משרד החינוך", "השר לירושלים והתפוצות": "המשרד לירושלים והתפוצות", "שר משאבי המים": None}
    # The feed put it right, or elsewhere.
    assert "LOOK AGAIN, the feed had ministry 987 and now has 1001" in read(closed(21260, ministry=1001)).corrections[0]


def test_a_chair_who_started_later_than_the_feed_says():
    known = CORRECTIONS[14376]
    chair = row(14376, 41, known.start.isoformat(), known.end.isoformat(), PersonID=known.person_id, CommitteeID=1)
    result = place([chair], [{"Id": 41, "Description": known.title}], COMMITTEES)
    assert (result.roles[14376]["start_date"], result.roles[14376]["end_date"]) == (date(2015, 1, 1), date(2015, 3, 31))
    assert "LOOK AGAIN" not in result.corrections[0]


def belonged(id_, start, end, faction=901, **more):
    return row(id_, 54, start, end, FactionID=faction, FactionName="סיעה ישנה ", **more)


def test_an_earlier_row_without_an_end_is_never_held_now():
    """One forgotten end from 1950 would make a minister of today."""
    result = older(row(1, 43, "1950-01-01"), belonged(2, "1950-01-01", None), minister(3, "שר האוצר", "1950-01-01", government=1),
                   row(4, 43, "1950-01-01", "1951-01-01"))
    assert (list(result.service), result.factions, result.roles) == ([4], {}, {})
    assert [line.split(",")[0] for line in result.left_out] == ["row 1", "row 2", "row 3"]
    assert all("without an end, though Knesset 24 is over" in line for line in result.left_out)


@pytest.mark.parametrize("wrong", [
    lambda: EarlierService(id=1, person_id=1, start_date=date(1950, 1, 1), end_date=date.max),  # without a number too
    lambda: EarlierService(id=1, person_id=1, term=1, start_date=date(1950, 1, 1), end_date=date.max),
    lambda: EarlierFaction(id=1, person_id=1, term=1, faction_id=1, faction_name="א", start_date=date(1950, 1, 1), end_date=date.max),
    lambda: Role(id=1, person_id=1, kind=RoleKind.speaker, title="א", term=24, acting=False, start_date=date(1950, 1, 1), end_date=date.max),
])
async def test_the_database_refuses_an_earlier_row_without_an_end(db, wrong):
    db.add(Person(id=1, first_name="א", last_name="ב"))
    await db.commit()
    db.add(wrong())
    with pytest.raises(IntegrityError):
        await db.commit()


def test_an_open_row_of_a_covered_knesset_that_is_over_is_kept_and_named():
    result = read(minister(1, "שר האוצר"), minister(2, "שר האוצר", start="2026-12-10", KnessetNum=26))
    assert list(result.roles) == [1, 2] and [line.split(",")[0] for line in result.still_open] == ["row 1"]


def test_before_the_first_knesset_only_the_government_counts():
    def then(id_, position, **more):
        return row(id_, position, "1948-05-14", "1949-02-14", **more) | {"KnessetNum": 0}
    rows = [then(1, 43), then(2, 54, FactionID=1, FactionName="א"), then(3, 42, CommitteeID=1),
            then(4, 39, DutyDesc="שר האוצר", GovMinistryID=5, GovMinistryName="משרד האוצר", GovernmentNum=0), row(5, 43) | {"KnessetNum": None}]
    result = place(rows, POSITION_NAMES, COMMITTEES)
    assert (list(result.roles), result.service, result.factions) == ([4], {}, {})
    assert "without the number of a Knesset" in result.left_out[0]
    assert result.left_out[1:] == ["3 rows of the council before the first Knesset, all but its government's"]


async def test_everyone_is_stored_and_a_second_read_changes_nothing(db):
    await write_roles(db, older(row(1, 43, "2021-05-01", "2022-01-01"), row(2, 42, "2021-05-01", "2022-01-01", CommitteeID=90)))
    await db.commit()
    everyone = [r for n in range(1, 401) for r in (
        row(n, 43, "2021-05-01", "2022-01-01", PersonID=n), belonged(1000 + n, "2021-05-01", "2022-01-01", PersonID=n))]
    everyone += [row(2000 + n, 42, "2021-05-01", "2022-01-01", CommitteeID=90, PersonID=n) for n in range(1, 101)]
    everyone += [row(2, 42, "2021-05-01", "2022-01-01", CommitteeID=90)]
    # From one person to many isn't a fault.
    assert await write_roles(db, older(*everyone)) == {"roles": 101, "new": 100, "changed": 0, "gone": 0}
    await db.commit()

    async def all_rows():
        return [(await db.execute(select(model.__table__).order_by(model.__table__.c.id))).all() for model in (Person, EarlierService, EarlierFaction, Role)]
    stored = await all_rows()
    assert [len(rows) for rows in stored] == [400, 400, 400, 101]
    assert (stored[1][0].term, stored[2][0].faction_name) == (24, "סיעה ישנה")
    assert await write_roles(db, older(*everyone)) == {"roles": 101, "new": 0, "changed": 0, "gone": 0}
    await db.commit()
    assert await all_rows() == stored


@pytest.mark.parametrize("position", [43, 54, 42])
async def test_when_one_part_lacks_too_much_nothing_of_the_read_is_written(db, position):
    rows = [r for n in range(1, 101) for r in (
        row(n, 43, "2021-05-01", "2022-01-01", PersonID=n), belonged(1000 + n, "2021-05-01", "2022-01-01", PersonID=n),
        row(2000 + n, 42, "2021-05-01", "2022-01-01", CommitteeID=90, PersonID=n))]
    await write_roles(db, older(*rows))
    await db.commit()
    fewer = [r | {"FinishDate": day("2022-02-01")} for r in rows if r["PositionID"] != position or r["Id"] % 1000 > 3]
    with pytest.raises(TooManyGone, match="3 of 100"):
        await write_roles(db, older(*fewer))
    # Even if someone went on and committed.
    await db.commit()
    for model in (EarlierService, EarlierFaction, Role):
        assert (await db.execute(select(func.count(), func.max(model.end_date)).select_from(model))).one() == (100, date(2022, 1, 1))
    assert await db.scalar(select(func.count()).select_from(RoleRead)) == 1


def as_in_the_feed(id_, **changes):
    """A row that we correct, as the feed had it."""
    known = CORRECTIONS[id_]
    in_committee = id_ == 16524
    fields = {
        "PersonID": known.person_id, "DutyDesc": known.title, "StartDate": day(known.start),
        "FinishDate": None if known.end == date.max else day(known.end), "KnessetNum": 24, "KNS_Person": MAN,
    } | changes
    position = 42 if in_committee else 40 if (known.shown or "").startswith("סג") or id_ in (4109, 22825) else 39
    given = {"CommitteeID": 1} if in_committee else {"GovMinistryID": known.ministry_id or 5, "GovMinistryName": "משרד", "GovernmentNum": 34}
    return row(id_, position) | given | fields


def test_the_reviewed_rows_of_the_past():
    ids = [id_ for id_, known in CORRECTIONS.items() if known.shown or known.left_out or known.ended_on or known.ministry_id == 1077]
    result = read(*map(as_in_the_feed, ids))
    assert len(ids) == len(result.corrections) and not any("LOOK AGAIN" in line for line in result.corrections)
    assert 16524 not in result.roles and not result.left_out and not result.odd_titles
    assert {id_: role["title"] for id_, role in result.roles.items() if CORRECTIONS[id_].shown} == {
        id_: known.shown for id_, known in CORRECTIONS.items() if known.shown}
    assert {id_ for id_, role in result.roles.items() if role["acting"]} == {
        23282, 23726, 30176, 23324, 23399, 18087, 21338, 22958, 23312, 18549, 20148}
    assert result.roles[22425]["end_date"] == date(1969, 11, 17)
    assert result.roles[23726]["end_date"] == date(2021, 4, 8)
    # Everything else keeps the feed's days.
    assert all(role["end_date"] == CORRECTIONS[id_].end for id_, role in result.roles.items() if id_ not in (22425, 23726, 30176, 23324, 3426))
    assert {role["ministry_id"] for id_, role in result.roles.items() if CORRECTIONS[id_].ministry_id == 1077} == {1303}


def test_a_reviewed_row_that_the_feed_has_changed_is_said():
    result = read(as_in_the_feed(16524, FinishDate=day("2014-01-01")), as_in_the_feed(4109, DutyDesc="סגן שר התיירות"),
                  as_in_the_feed(23726, FinishDate=day("2021-04-07")))
    assert all("LOOK AGAIN" in line for line in result.corrections) and list(result.roles) == [4109, 23726]
    assert result.roles[23726]["end_date"] == date(2021, 4, 7)


async def test_one_post_that_the_feed_has_twice_is_one(db):
    twin = as_in_the_feed(18051, GovMinistryName="משרד ההסברה")
    await write_roles(db, older(twin, twin | {"Id": 17291, "GovMinistryID": 1303, "GovMinistryName": "המשרד לנושאים אסטרטגיים והסברה"}))
    await db.commit()
    assert len(history(await db.scalars(select(Role)))) == 1
    assert [m.name for m in await db.scalars(select(Ministry))] == ["המשרד לנושאים אסטרטגיים והסברה"]


async def test_a_title_is_no_ministry_and_a_ministry_has_the_name_of_its_time(db):
    await write_roles(db, older(minister(1, "המשנה לראש הממשלה", "2005-01-10", "2005-11-23", ministry=1392, name="המשנה לראש הממשלה", government=30),
                                minister(2, "שר האנרגיה", "2015-05-14", "2019-04-30", ministry=1202, name="משרד האנרגיה והמים", government=34)))
    await db.commit()
    assert {h.title: h.ministry_name for h in history(await db.scalars(select(Role)))} == {
        "המשנה לראש הממשלה": None, "שר האנרגיה": "משרד האנרגיה"}


async def test_the_stand_ins_of_2021_at_water_and_social_equality(db):
    water, equality = dict(GovMinistryID=1203, GovMinistryName="משרד האנרגיה"), dict(GovMinistryID=1295, GovMinistryName="המשרד לשוויון חברתי")
    result = older(*(as_in_the_feed(id_, GovernmentNum=35, **ministry) for id_, ministry in (
        (23502, water), (23722, water), (24044, water), (23504, equality), (23726, equality))))
    assert not any("LOOK AGAIN" in line for line in result.corrections)
    await write_roles(db, result)
    await db.commit()
    held = {pid: history(await db.scalars(select(Role).where(Role.person_id == pid))) for pid in (477, 23568)}
    assert [(h.title, str(h.start), str(h.end), h.at_the_latest, h.ministry_name) for own in held.values() for h in own] == [
        ("שר משאבי המים", "2021-05-03", "2021-06-13", False, None),
        ("ממלא מקום שר משאבי המים", "2021-01-08", "2021-03-27", False, None),
        ("ממלא מקום השרה לשוויון חברתי", "2021-01-08", "2021-04-08", False, "המשרד לשוויון חברתי")]


async def test_the_list_of_corrections_is_the_one_the_import_applies(client, db):
    db.add_all(Person(id=id_, first_name="א", last_name=str(id_)) for id_ in {c.person_id for c in CORRECTIONS.values()})
    await db.commit()
    said = (await client.get("/api/roles/corrected")).json()
    assert [(t["wrong"], t["right"]) for t in said["titles"]] == list(SPELLING)
    assert [m["right"] for m in said["ministries"]] == ["משרד האנרגיה"]
    # But for the one whose limit is later than its end, so the site shows it as it is.
    listed = {(r["title"], r["start"]) for r in said["roles"]}
    assert {(c.title, str(c.start)) for c in CORRECTIONS.values()} - listed == {("ממלא מקום השרה לשוויון חברתי", "2021-01-08")}
    assert len(said["roles"]) == len(CORRECTIONS) - 1
    for one in said["roles"]:
        assert one["source"].endswith(".") and "עותק" not in one["source"]
        # Nothing else may be linked.
        assert re.match(r"https://(www\.gov\.il/he/pages/|he\.wikipedia\.org/wiki/)", one["source_url"] or "https://www.gov.il/he/pages/")
        # What the visitor reads on the two lines is never the same.
        if shown := one["shown"]:
            for what in ("ministry", "government"):
                assert (one[what] is None) == (shown[what] is None) and (one[what] is None or one[what] != shown[what])
            theirs, ours = ([row["title"], row["start"], row["end"], row["ministry"], row["government"]] for row in (one, shown))
            assert theirs != ours
    assert sum("wikipedia" in (one["source_url"] or "") for one in said["roles"]) == 1
    # Those for which nothing official was found.
    assert {id_ for id_, c in CORRECTIONS.items() if "וויקיפדיה" in c.source} == {22425, 23343, 23344, 14376, 16524}


def test_a_start_that_is_earlier_than_the_feeds():
    days = {id_: r["start_date"] for id_, r in read(*map(as_in_the_feed, (18549, 32122, 32262, 21205, 23324))).roles.items()}
    assert days == {18549: date(2016, 6, 2), 32122: date(2025, 1, 23), 32262: date(2025, 6, 16), 21205: date(2019, 8, 18), 23324: date(2008, 1, 22)}
    # The feed may have put it right.
    changed = read(as_in_the_feed(32122, StartDate=day("2025-01-24")))
    assert "LOOK AGAIN" in changed.corrections[0] and changed.roles[32122]["start_date"] == date(2025, 1, 24)


def test_whoever_stood_in_is_not_shown_as_the_minister_and_the_other_way_round():
    result = read(*map(as_in_the_feed, (18549, 23284)))
    assert [(r["title"], r["acting"]) for r in result.roles.values()] == [("ממלא מקום השר להגנת הסביבה", True), ("שר התיירות", False)]


def test_an_end_that_we_calculated_is_only_the_latest_one():
    """The method page says so of all of them."""
    assert {id_ for id_, c in CORRECTIONS.items() if "calculation" in c.basis} == {id_ for id_, c in CORRECTIONS.items() if c.at_the_latest}
