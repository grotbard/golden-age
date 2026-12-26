from datetime import date

import pytest
from sqlalchemy import func, select

from app.models import Ministry, MinistryId, Person, Role, RoleKind, ServicePeriod
from app.role_history import history, in_government, main_role
from app.roles import KINDS, POSITIONS, SAME_MINISTRY, TooManyGone, ministry_key, place, write_roles

from .test_sync import Feed

POSITION_NAMES = [{"Id": id_, "Description": name} for id_, name in (
    (39, "שר"), (40, "סגן שר"), (41, 'יו"ר ועדה'), (42, "חבר ועדה"), (45, "ראש הממשלה"), (50, "סגן ראש הממשלה"),
    (51, 'מ"מ ראש הממשלה'), (57, "שרה"), (66, "חברת ועדה"), (67, 'מ"מ חבר ועדה'), (122, "יושב–ראש הכנסת"), (31, "משנה לראש הממשלה"))]
COMMITTEES = [
    {"Id": 1, "Name": "ועדת הכספים", "KnessetNum": 25, "CommitteeTypeDesc": "ועדה ראשית", "ParentCommitteeID": None},
    {"Id": 2, "Name": "ועדת משנה", "KnessetNum": 25, "CommitteeTypeDesc": "ועדת משנה", "ParentCommitteeID": 1},
    {"Id": 3, "Name": "הוועדה המסדרת", "KnessetNum": 25, "CommitteeTypeDesc": "ועדה מיוחדת", "ParentCommitteeID": None}]
MAN = {"FirstName": "רון", "LastName": "לוי", "GenderDesc": "זכר"}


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
    assert len({name for names in SAME_MINISTRY for name in names}) == sum(map(len, SAME_MINISTRY))


def test_a_role_of_one_day_is_kept_whatever_its_hours():
    one = row(1, 42, CommitteeID=1) | {"StartDate": "2025-07-20T10:04:00+03:00", "FinishDate": "2025-07-20T00:00:00+03:00"}
    result = read(one)
    assert result.roles[1]["start_date"] == result.roles[1]["end_date"] == date(2025, 7, 20) and not result.left_out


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
        "ממלאת מקום חבר ועדה": row(3, 67, CommitteeID=1, DutyDesc="ממלא מקום חבר ועדה המשותפת של"),
        "ממלא מקום חבר ועדה": row(4, 67, CommitteeID=1, KNS_Person=MAN),
        "סגן ראש הממשלה": minister(5, "סדן ראש הממשלה", position=50),
        "משנה לראש הממשלה": minister(6, "המשנה לראש הממשלה", position=31),
        "ממלא מקום שר האוצר": minister(7, "ממלא מקום שר האוצר"),
        "ממלא מקום ראש הממשלה": minister(8, "ממלא מקום ראש הממשלה", position=51, KNS_Person=MAN),
        "יושב–ראש הכנסת": row(9, 122, DutyDesc="יושב-ראש הכנסת"),
        "סגן שר": minister(10, "משהו אחר", position=40),
        "שר הבריאות": minister(11, "שר משרד הבריאות"),
        "ממלאת מקום שרת החינוך": minister(12, "ממלאת מקום שרת משרד החינוך"),
        "שר במשרד האוצר": minister(13, "שר במשרד האוצר"),
        "שר נוסף במשרד המשפטים": minister(14, "שר נוסף במשרד המשפטים"),
    }
    result = read(*titles.values())
    assert [r["title"] for r in result.roles.values()] == list(titles)
    assert [id_ for id_, r in result.roles.items() if r["acting"]] == [7, 12]  # the prime minister's stand-in is an office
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
    assert ministry_key("המשרד לביטחון לאומי") == ministry_key("המשרד לביטחון פנים") != ministry_key("משרד הביטחון")
    assert ministry_key("משרד ירושלים ומסורת ישראל") != ministry_key("משרד ירושלים ומורשת") == ministry_key("משרד המורשת")
    assert len({ministry_key(n) for n in ("משרד העבודה", "משרד העבודה והרווחה", "המשרד לקידום מעמד האישה", "המשרד לשוויון חברתי")}) == 4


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
    noa = {"PersonID": 3, "KNS_Person": {"FirstName": "נועה", "LastName": "אור", "GenderDesc": "נקבה"}}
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
    noa_out, ron_out = {"name": "נועה אור", "titles": ["שרת התרבות"]}, {"name": "רון לוי", "titles": ["שר העלייה", "השר המקשר בין הממשלה לבין הכנסת"]}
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
