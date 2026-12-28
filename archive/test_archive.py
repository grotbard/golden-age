import fcntl
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import httpx
import pytest

import feed as real
from conftest import DAY
from feed import PAUSE, TRIES, Table, after, tables_of
from left_out import KNOWN, LEFT_OUT, MAY_READ, NEVER
from private import SIGN, looks, without_numbers

LATER = "2099-01-01T10:00:00+02:00"


def asked(feed, name):
    return [filter_ for table, filter_ in feed.asked if table == name]


async def test_reads_every_table_to_its_end(do, feed, sql):
    code, said = await do("first")
    # The last one counts again, since a long read began long ago.
    assert code == 0 and asked(feed, "KNS_Vote") == [None, "(Id gt 297)", "(Id gt 594)", None] and asked(feed, "KNS_Position") == [None]
    assert do.waits == [PAUSE] * len(feed.asked), "a pause before every request"
    assert "KNS_Vote: 250 rows, complete on" in said and "KNS_Position: 3 rows, complete on" in said and "Left out: no field" in said
    row, updated = (await sql('SELECT row::text, last_updated::text FROM feed."KNS_Vote" WHERE id = 3'))[0]
    assert json.loads(row) == feed.rows("KNS_Vote")[0] and updated.startswith("2020-01-01")
    feed.asked.clear()
    assert (await do("first"))[0] == 0 and feed.asked == [("$metadata", None)], "nothing is read twice"


async def test_a_read_that_is_stopped_goes_on_from_its_place(do, feed, sql):
    feed.wrong[5] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        await do("first")
    assert await sql('SELECT count(*) FROM feed."KNS_Vote"') == [(198,)]
    assert "KNS_Vote: 198 rows, NOT COMPLETE, 198 of 250 rows" in (await do("report"))[1]
    feed.asked.clear()
    code, said = await do("first")
    assert code == 0 and asked(feed, "KNS_Vote") == ["(Id gt 594)", None] and not asked(feed, "KNS_Position") and "250 rows, complete" in said


async def test_a_page_is_saved_with_its_place_or_not_at_all(do, feed, sql):
    await do("tables")
    await sql("CREATE FUNCTION no() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.pages = 2 THEN RAISE 'no'; END IF; RETURN NEW; END $$")
    await sql("CREATE TRIGGER no BEFORE UPDATE ON archive.passes FOR EACH ROW EXECUTE FUNCTION no()")
    code, said = await do("first")
    assert code == 1 and "STOPPED: no" in said
    assert await sql('SELECT count(*) FROM feed."KNS_Vote"') == [(99,)]


@pytest.mark.parametrize("answer", [
    httpx.Response(429), httpx.Response(473), httpx.Response(403), httpx.Response(302, headers={"location": "https://x"}),
    httpx.Response(200, text="<html>Access denied</html>"), httpx.Response(200, json={"value": []}),
])
async def test_a_refusal_stops_it_at_once(do, feed, sql, answer):
    feed.wrong[4] = answer
    code, said = await do("first")
    assert code == 1 and "STOPPED" in said and len(feed.asked) == 4 and set(do.waits) == {PAUSE}
    assert await sql('SELECT count(*) FROM feed."KNS_Vote"') == [(99,)]
    assert "STOPPED" in (await sql("SELECT what FROM archive.problems"))[0][0]


async def test_the_feeds_own_failure_is_tried_again_ever_more_slowly(do, feed):
    page = {"@odata.count": 250, "value": feed.rows("KNS_Vote")[:7]}
    feed.wrong |= {3: httpx.Response(500), 4: httpx.ConnectTimeout("x"), 5: httpx.Response(200, json=page)}
    code, said = await do("first")
    assert code == 0 and [w for w in do.waits if w != PAUSE] == [*TRIES[:3]] and "Problems and news: 3" in said
    assert [*TRIES] == sorted(TRIES) and TRIES[-1] == 3600


async def test_it_gives_up_in_the_end(do, feed):
    feed.wrong = {n: httpx.Response(503) for n in range(3, 50)}
    code, said = await do("first")
    assert code == 1 and len(feed.asked) == 2 + len(TRIES) + 1 and "STOPPED: KNS_Vote: status 503, 8 times" in said


async def test_the_sites_own_check_goes_first(do, feed):
    running = [True, True, False]
    await do("tables", busy=lambda: running.pop(0) if running else False)
    assert do.waits == [60, 60, PAUSE]


async def test_a_changed_row_keeps_what_it_said(do, feed, sql):
    await do("first")
    votes = feed.rows("KNS_Vote")
    votes[0] |= {"Name": "אחר", "LastUpdatedDate": LATER}
    votes[1]["Name"] = "בלי תאריך"
    feed.asked.clear()
    code, said = await do("new")
    assert code == 0 and asked(feed, "KNS_Vote")[0].startswith("(LastUpdatedDate ge ") and "1 changed" in said
    assert await sql("SELECT row_id, row->>'Name' FROM archive.versions") == [("3", "שורה 1")]
    assert await sql("""SELECT row->>'Name' FROM feed."KNS_Vote" WHERE id < 7 ORDER BY id""") == [("אחר",), ("שורה 2",)]
    said = (await do("again"))[1]
    assert "2 changed, 1 of them without a new date" in said
    assert await sql("""SELECT row->>'Name' FROM feed."KNS_Vote" WHERE id = 6""") == [("בלי תאריך",)]


async def test_a_daily_read_goes_two_days_further_back(do, feed, sql):
    await do("first")
    await do("new")
    assert (await sql("SELECT p.since = (SELECT begun_at FROM archive.passes WHERE name = p.name AND kind = 'all') - interval '2 days'"
                      " FROM archive.passes p WHERE kind = 'since'")) == [(True,), (True,)]


async def test_a_gone_row_is_marked_and_kept(do, feed, sql):
    await do("first")
    gone = feed.rows("KNS_Vote").pop(10)
    assert "NOT COMPLETE, the feed had 249 rows" in (await do("new"))[1]
    said = (await do("again"))[1]
    assert "KNS_Vote: 249 rows, complete" in said and "1 gone" in said
    assert await sql('SELECT id FROM feed."KNS_Vote" WHERE gone_since IS NOT NULL') == [(gone["Id"],)]
    feed.rows("KNS_Vote").append(gone)
    said = (await do("again"))[1]
    assert "KNS_Vote: 250 rows, complete" in said and "1 came back" in said


async def test_many_gone_at_once_are_not_believed(do, feed, sql):
    await do("first")
    del feed.rows("KNS_Vote")[:3]
    said = (await do("again"))[1]
    assert "3 SEEMED GONE AT ONCE" in said and "NOT COMPLETE, the feed had 247 rows" in said
    assert await sql('SELECT count(gone_since) FROM feed."KNS_Vote"') == [(0,)]


async def test_a_new_field_is_kept_and_reported_and_makes_no_copies(do, feed, sql):
    await do("first")
    feed.tables["KNS_Vote"][1]["Colour"] = "Edm.String"
    for row in feed.rows("KNS_Vote"):
        row["Colour"] = "ירוק"
    feed.add("KNS_New", 2)
    code, said = await do("again")
    assert code == 0 and "KNS_Vote: a new field, held back until a person looks: Colour" in said and "KNS_New: a new table" in said
    green = """SELECT count(*) FROM feed."KNS_Vote" WHERE row->>'Colour' = 'ירוק'"""
    assert await sql(green) == [(0,)] and "Colour" not in feed.chosen["KNS_Vote"], "nobody has looked at it"
    assert "`again --table KNS_Vote` asks for them" in (await do("seen", "--table", "KNS_Vote"))[1]
    await do("again")
    assert await sql(green) == [(250,)]
    assert await sql("SELECT count(*) FROM archive.versions") == [(0,)]
    del feed.tables["KNS_New"]
    assert "KNS_New: the feed doesn't name this table any more" in (await do("tables"))[1]


async def test_a_table_without_an_address_and_an_empty_one_are_only_named(do, feed):
    feed.add("KNS_Empty", 0)
    feed.add("KNS_Lost", 1)
    feed.tables["KNS_Lost"] = (*feed.tables["KNS_Lost"][:2], None)
    code, said = await do("first")
    assert code == 0 and "KNS_Lost: 0 rows, nothing at its address" in said and "KNS_Empty: 0 rows, complete" in said and "KNS_Vote: 250 rows, complete" in said


async def test_a_table_whose_rows_have_two_keys_is_not_gone_through(do, feed):
    rows = [{"Bill": f"ח'{n // 7}", "Item": n} for n in range(150)]
    feed.tables["KNS_Pair"] = (("Bill", "Item"), {"Bill": "Edm.String", "Item": "Edm.Int32"}, rows)
    code, said = await do("first", "--table", "KNS_Pair")
    assert code == 1 and "a key of several fields" in said and len(asked(feed, "KNS_Pair")) == 1


async def test_a_field_that_is_left_out_is_never_asked_for(do, feed, sql):
    out = {"KNS_Vote": frozenset({"Name"})}
    code, said = await do("first", left_out=out)
    assert code == 0 and "Left out: KNS_Vote: Name" in said and "KNS_Vote: 250 rows, complete" in said and "not in any row" not in said
    assert await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ? 'Name'""") == [(0,)]
    assert await sql("""SELECT count(*) FROM feed."KNS_Position" WHERE row ? 'Name'""") == [(3,)]
    assert feed.chosen == {"KNS_Vote": ["Id", "LastUpdatedDate"], "KNS_Position": None}
    assert (await do("verify", left_out=out))[0] == 0
    # It comes back when the list is empty again, and nothing counts as changed.
    said = (await do("again"))[1]
    assert "changed" not in said and await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ? 'Name'""") == [(250,)]


async def test_what_was_stored_before_is_removed_too(do, feed, sql):
    await do("first")
    feed.rows("KNS_Vote")[0] |= {"Name": "אחר", "LastUpdatedDate": LATER}
    await do("new")
    await do("report", left_out={"KNS_Vote": frozenset({"Name"})})
    assert await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ? 'Name'""") == [(0,)]
    assert await sql("SELECT count(*), count(*) FILTER (WHERE row ? 'Name') FROM archive.versions") == [(1, 0)]


async def test_random_pages_against_the_feed(do, feed, sql):
    await do("first")
    feed.asked.clear()
    code, said = await do("verify")
    asks = [one for one in feed.asked if one[0] != "$metadata"]
    # Ten pages of the three rows of one table, and ten of five rows.
    assert code == 0 and "80 of 80 rows equal the feed, in 20 of 20 pages" in said and len(asks) == 20
    assert all(re.fullmatch(r"\(Id gt \d+\)", asked) for _, asked in asks), "the question of every read"
    assert do.waits == [PAUSE] + [3] * 20
    feed.rows("KNS_Position")[0]["Name"] = "אחר"
    del feed.rows("KNS_Position")[1]
    code, said = await do("verify", "--pages", 2)
    assert code == 1 and "3 differs in Name; 6 is gone from the feed" in said and "6 of 8 rows" in said
    await sql('DELETE FROM feed."KNS_Position" WHERE id = 9')
    assert "KNS_Position from 3: 3 differs in Name; 6 is gone from the feed" in (await do("verify", "--pages", 2))[1]


async def test_a_comparison_that_is_refused_says_what_it_found(do, feed):
    await do("first")
    feed.asked.clear()
    feed.wrong[5] = httpx.Response(473)
    code, said = await do("verify")
    assert code == 1 and len(feed.asked) == 5 and "refused, status 473" in said and "in 3 of 20 pages" in said and said.count(": equal") == 3


async def test_the_trial_keeps_to_its_pages_and_goes_on(do, feed, sql):
    feed.add("KNS_Result", 5000)
    feed.wrong[9] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        await do("trial", "--pages", 20)
    code, said = await do("trial", "--pages", 20)
    assert code == 0 and (await sql("SELECT sum(pages) FROM archive.passes"))[0][0] <= 20
    assert "KNS_Vote: 250 rows, complete" in said and "KNS_Result: 1,042 rows, NOT COMPLETE, 1,042 of 5,000 rows" in said
    assert "bytes a row with its index" in said and "when everything is read" in said and "Time: 15 pages" in said
    # The start, the middle and the end.
    assert await sql('SELECT min(id), max(id) FROM feed."KNS_Result" WHERE id BETWEEN 7000 AND 13000') == [(7503, 9579)]
    before = len(feed.asked)
    await do("trial", "--pages", 20)
    assert len(feed.asked) == before + 1, "it is over"


def saved_file(tmp_path, feed, *, rows=None, ended=DAY, fields="Id,LastUpdatedDate"):
    path = tmp_path / "raw.db"
    file = sqlite3.connect(path)
    with file:
        file.execute("CREATE TABLE places (name, fields, last_id, counted, pages, begun_at, ended_at)")
        file.execute("CREATE TABLE KNS_Vote (id, row, last_updated, first_read_at, last_read_at, gone_since)")
        file.execute("INSERT INTO places VALUES ('KNS_Vote', ?, 750, 250, 3, ?, ?)", (fields, DAY, ended))
        file.executemany("INSERT INTO KNS_Vote VALUES (?, ?, ?, ?, ?, NULL)", [
            (row["Id"], json.dumps({f: row[f] for f in fields.split(",")}), row["LastUpdatedDate"], DAY, DAY) for row in feed.rows("KNS_Vote")[:rows]])
    file.close()
    return path


async def test_takes_an_earlier_read_from_its_file(do, feed, sql, tmp_path):
    path = saved_file(tmp_path, feed)
    held = path.read_bytes()
    assert "First: `tables`" in (await do("file", path))[1]
    await do("tables")
    feed.asked.clear()
    code, said = await do("file", path)
    assert code == 0 and feed.asked == [] and path.read_bytes() == held
    assert "KNS_Vote: 250 rows, complete on 01.01.2020" in said and "not in any row yet: Name" in said
    assert await sql('SELECT DISTINCT first_read_at = $1::text::timestamptz FROM feed."KNS_Vote"', DAY) == [(True,)]
    assert "left alone" in (await do("file", path))[1]
    await do("first")
    assert asked(feed, "KNS_Vote") == [], "it isn't read again"
    said = (await do("again", "--table", "KNS_Vote"))[1]
    assert "changed" not in said and "not in any row yet" not in said


@pytest.mark.parametrize("wrong", [{"rows": 249}, {"ended": None}])
async def test_a_file_that_isnt_whole_is_refused(do, feed, sql, tmp_path, wrong):
    await do("tables")
    code, said = await do("file", saved_file(tmp_path, feed, **wrong))
    assert code == 1 and "STOPPED: KNS_Vote" in said and await sql('SELECT count(*) FROM feed."KNS_Vote"') == [(0,)]


async def test_refuses_a_database_with_other_tables(do, feed, sql):
    await sql("CREATE TABLE decisions (id int)")
    code, said = await do("first")
    assert code == 1 and "needs one of its own" in said and feed.asked == []


def test_a_key_of_several_fields_is_refused_by_us():
    with pytest.raises(real.Stopped, match="several fields"):
        after(Table("T", ("A", "B"), {"A": "Edm.String", "B": "Edm.Int32"}), ["ח'", 5])
    assert after(Table("T", ("A",), {"A": "Edm.String"}), ["ח'"]) == "A gt 'ח'''"


@pytest.mark.parametrize("text", [b"<html>", b"<a/>"])
def test_a_description_that_cant_be_read(text):
    with pytest.raises(Exception, match="the feed's description"):
        tables_of(text)


async def test_the_whole_trial_as_it_is_planned(do, feed, sql, tmp_path):
    """The first tables come from the file, without some of their fields; then it is stopped once."""
    feed.add("KNS_Result", 5000)
    path = saved_file(tmp_path, feed)
    file = sqlite3.connect(path)
    with file:
        file.execute("UPDATE places SET pages = 306")
    file.close()
    assert (await do("tables"))[0] == (await do("file", path))[0] == 0
    feed.asked.clear()
    feed.wrong[5] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        await do("trial", "--pages", 20)
    code, said = await do("trial", "--pages", 20)
    read = (await sql("SELECT sum(pages) FROM archive.passes WHERE kind <> 'file'"))[0][0]
    assert code == 0 and 10 <= read <= 20 and asked(feed, "KNS_Vote") == [], "the file's tables are whole already"
    assert "KNS_Position: 3 rows, complete" in said and "KNS_Vote: 250 rows, complete" in said and "of 5,000 rows" in said
    code, said = await do("verify", "--pages", 20)
    assert code == 0 and "in 20 of 20 pages" in said and "differs" not in said and "gone" not in said
    assert "Not compared, since our rows don't have them: Name" in said


async def test_the_site_goes_first_by_its_lock(monkeypatch, tmp_path):
    lock = tmp_path / "lock"
    monkeypatch.setattr(real, "FEED_LOCK", str(lock))
    assert real.the_site_asks() is False and not lock.exists()
    with lock.open("w") as held:
        assert real.the_site_asks() is False
        fcntl.flock(held, fcntl.LOCK_SH)
        assert real.the_site_asks() is True
    assert real.the_site_asks() is False, "the system lets go when the file is closed"


def test_both_sides_mean_the_same_lock():
    site = (Path(__file__).parents[1] / "backend/app/feed_lock.py").read_text()
    assert re.search(r'^FEED_LOCK = "(.+)"$', site, re.M)[1] == real.FEED_LOCK


@pytest.mark.parametrize(("table", "field", "said_so"), [
    ("KNS_Vote", "name", "KNS_Vote has no field name"), ("KNS_Votes", "Name", "no table KNS_Votes"), ("KNS_Vote", "Id", "can't be left out")])
async def test_a_misspelt_name_among_the_left_out_stops_it(do, feed, sql, table, field, said_so):
    out = {table: frozenset({field})}
    for command in ("first", "report"):
        code, said = await do(command, left_out=out)
        assert code == 1 and said_so in said
    assert not asked(feed, "KNS_Vote")
    await do("first")
    assert (await do("report", left_out=out))[0] == 1
    assert await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ?& '{Id,Name}'""") == [(250,)]


async def test_what_is_left_out_goes_also_from_what_the_feed_dropped(do, feed, sql):
    await do("first")
    del feed.tables["KNS_Vote"]
    del feed.tables["KNS_Position"][1]["Name"]
    for row in feed.rows("KNS_Position"):
        del row["Name"]
    out = {"KNS_Vote": frozenset({"Name"}), "KNS_Position": frozenset({"Name"})}
    assert (await do("tables"))[0] == 0
    assert (await do("tables", left_out=out))[0] == 0, "a field that it once had is no mistake"
    for name in out:
        assert await sql(f"""SELECT count(*) FROM feed."{name}" WHERE row ? 'Name'""") == [(0,)]


async def test_a_value_that_postgres_cant_keep_stops_nothing(do, feed, sql):
    votes = feed.rows("KNS_Vote")
    votes[0]["Name"], votes[1]["LastUpdatedDate"], votes[2]["Name"] = "א\0ב", "0001-01-01T00:00:00+02:00", "\ud83d"
    code, said = await do("first")
    assert code == 0, said
    assert "KNS_Vote: 250 rows, complete" in said and "Problems and news: 3" in said
    assert "KNS_Vote 3: Name has a value" in said and "KNS_Vote 6: LastUpdatedDate can't be used as a time" in said and "0001-" not in said
    assert await sql("""SELECT row->>'Name', last_updated IS NULL FROM feed."KNS_Vote" WHERE id IN (3, 6) ORDER BY id""") == [("א␀ב", False), ("שורה 2", True)]
    said = (await do("again"))[1]
    assert "changed" not in said and "Problems and news: 3" in said, "it is said once"
    code, said = await do("verify", "--pages", 20)
    assert code == 0, said


async def test_a_person_can_say_that_rows_are_really_gone(do, feed, sql):
    await do("first")
    feed.rows("KNS_Position").pop()
    said = (await do("again"))[1]
    assert "1 SEEMED GONE AT ONCE" in said and "`gone --table KNS_Position --rows 1`" in said
    feed.asked.clear()
    assert "1 rows are held back, not 2" in (await do("gone", "--table", "KNS_Position", "--rows", 2))[1]
    assert "KNS_Vote: no rows are held back" in (await do("gone", "--table", "KNS_Vote", "--rows", 1))[1]
    code, said = await do("gone", "--table", "KNS_Position", "--rows", 1)
    assert code == 0 and feed.asked == [] and "KNS_Position: 2 rows, complete" in said and "1 gone" in said
    assert await sql('SELECT id FROM feed."KNS_Position" WHERE gone_since IS NOT NULL') == [(9,)]


LOBBYISTS = frozenset({"V_Lobbyists", "V_LobbyistsClients"})


async def test_the_tables_about_private_people_are_never_asked_for(do, feed, sql):
    feed.add("V_Lobbyists", 5, IdentityNumber="Edm.String")
    feed.add("V_LobbyistsClients", 5)
    for command in (["first"], ["new"], ["again"], ["trial", "--pages", 20], ["verify"], ["tables"], ["report"]):
        assert (await do(*command, never=LOBBYISTS))[0] == 0
    for command in ("first", "new", "again"):
        code, said = await do(command, "--table", "V_Lobbyists", never=LOBBYISTS)
        assert code == 1 and "not one that may be read: V_Lobbyists" in said
    code, said = await do("first", never=LOBBYISTS, may_read=frozenset(feed.tables))
    assert code == 0 and not asked(feed, "V_Lobbyists"), "never is stronger than the other list"
    assert not [name for name, _ in feed.asked if name.startswith("V_")]
    assert await sql("SELECT count(*) FROM pg_tables WHERE tablename LIKE 'V%'") == [(0,)]
    assert "Never asked for: V_Lobbyists, V_LobbyistsClients" in (await do("report", never=LOBBYISTS))[1]
    del feed.tables["V_Lobbyists"]
    assert (await do("new", never=LOBBYISTS))[0] == 0, "the feed may stop naming one"


async def test_a_misspelt_table_that_is_never_asked_for_stops_it(do, feed, sql):
    feed.add("V_Lobbyists", 5)
    code, said = await do("first", never=frozenset({"V_Lobbyist"}))
    assert code == 1 and "no table V_Lobbyist" in said and not asked(feed, "V_Lobbyists") and not asked(feed, "KNS_Vote")


async def test_a_table_that_is_already_stored_isnt_passed_over_in_silence(do, feed):
    feed.add("V_Lobbyists", 5)
    await do("first")
    code, said = await do("report", never=frozenset({"V_Lobbyists"}))
    assert code == 1
    code, said = await do("new", never=frozenset({"V_Lobbyists"}))
    assert code == 1 and "the archive already has V_Lobbyists" in said


async def test_only_the_tables_on_the_list_are_read(do, feed, sql):
    listed = frozenset(feed.tables)
    feed.add("KNS_Letters", 5, Sender="Edm.String")
    for command in (["first"], ["new"], ["again"], ["trial", "--pages", 20], ["verify"], ["tables"]):
        assert (await do(*command, may_read=listed))[0] == 0
    assert "not one that may be read" in (await do("first", "--table", "KNS_Letters", may_read=listed))[1]
    assert not asked(feed, "KNS_Letters") and await sql("SELECT to_regclass('feed.\"KNS_Letters\"') IS NULL") == [(True,)]
    said = (await do("report", may_read=listed))[1]
    assert said.startswith("A PERSON MUST LOOK") and "- KNS_Letters, NOT LET IN and not read. Its fields: Id, Name, Sender, LastUpdatedDate" in said
    code, said = await do("first", may_read=listed | {"KNS_Letters"})
    assert code == 0 and "MUST LOOK" not in said and "KNS_Letters: 5 rows, complete" in said
    code, said = await do("again", may_read=listed)
    assert code == 0 and "KNS_Letters: 5 rows, not let in any more" in said and len(asked(feed, "KNS_Letters")) == 1


async def test_a_misspelt_table_that_may_be_read_stops_it(do, feed):
    code, said = await do("first", may_read=frozenset({"KNS_Vote", "KNS_Positions"}))
    assert code == 1 and "no table KNS_Positions" in said and not asked(feed, "KNS_Vote")


async def test_new_fields_are_named_until_a_person_looked(do, feed):
    await do("first")
    feed.tables["KNS_Vote"][1]["Colour"] = "Edm.String"
    await do("tables")
    said = (await do("tables"))[1]
    assert said.startswith("A PERSON MUST LOOK") and "- KNS_Vote, new fields, held back: Colour" in said
    code, said = await do("seen", "--table", "KNS_Vote")
    assert code == 0 and "MUST LOOK" not in said
    assert "has no new fields" in (await do("seen", "--table", "KNS_Vote"))[1]


ID, PHONE, MAIL = "an identity number", "a phone number", "an e-mail address"


@pytest.mark.parametrize(("value", "text", "links"), [
    ("ת.ז. 123456782.", {ID}, set()), ("12345678-2", {ID}, set()), ("1234567890", set(), set()), ("12345678", set(), set()),
    ("050-1234567", {PHONE}, set()), ("(02) 675-3333", {PHONE}, set()), ("+972-50-123-4567", {PHONE}, set()), ("03\u200e-6753333", {PHONE}, set()),
    ("0501234567", {PHONE}, set()), ("כתבו אל a.b@example.org.il", {MAIL}, set()), ("050-1234567, a@b.co", {PHONE, MAIL}, set()),
    ("2020-01-01T10:00:00+02:00", set(), set()), ('הצעת חוק התקציב, התשפ"ה-2025', set(), set()), ("פ/1234/25", set(), set()),
    ("https://fs.example.org/25/law/25_lst_123456782.pdf", set(), {ID}), ("\\\\fs\\שם תיקייה\\123456782.doc", set(), {ID}),
    ("25/law/123456782.pdf", set(), {ID}), ("123456782.pdf", {ID}, set()), ("ראו https://a.org/123456782 וגם 050-1234567", {PHONE}, {ID}),
])
def test_what_looks_private(value, text, links):
    assert looks(value) == (text, links)


async def test_what_looks_private_is_counted_and_never_said(do, feed, sql):
    feed.add("KNS_Letters", 4, Path="Edm.String")
    for row, name in zip(feed.rows("KNS_Letters"), ("מאת 123456782", "050-1234567", "123456783 a.b@example.org", "דבר")):
        row["Name"], row["Path"] = name, "https://example.org/987654321.pdf"
    await do("first")
    feed.rows("KNS_Vote")[0]["Name"] = "054-7654321"
    await do("again")
    feed.rows("KNS_Vote")[0]["Name"] = "דבר"
    await do("again")
    feed.asked.clear()
    code, said = await do("private")
    assert code == 0 and feed.asked == []
    text, links = said.split("The same inside links")
    assert "- KNS_Letters.Name: 1 like an identity number, 1 like a phone number, 1 like an e-mail address (of 4)" in text
    assert "- KNS_Vote.Name: 1 like a phone number (of 252)" in text, "also what a row said before"
    assert "Path" not in text and "- KNS_Letters.Path: 4 like an identity number (of 4)" in links
    said += (await do("trial", "--pages", 20))[1]
    assert said.count("What looks private") == 2
    for value in ("123456782", "123456783", "1234567", "7654321", "987654321", "example.org"):
        assert value not in said


def test_what_we_really_leave_out():
    assert LEFT_OUT == {"KNS_Person": {"Email", "GenderID", "GenderDesc"},
                        "KNS_LawCorrections": {"LastUpdatedBy"}, "KNS_IsraelLawLawCorrections": {"LastUpdatedBy"}}
    assert NEVER == LOBBYISTS
    assert len(MAY_READ) == 46 and not MAY_READ & NEVER and LEFT_OUT.keys() <= MAY_READ


@pytest.mark.parametrize("at", [50, 98, 99])
async def test_a_key_that_comes_twice(do, feed, sql, at):
    """Also when the two are on both sides of the end of a page."""
    votes = feed.rows("KNS_Vote")
    votes.insert(at, dict(votes[at]))
    code, said = await do("first")
    assert code == 0 and "KNS_Vote: 250 rows, complete" in said and "1 came twice and are kept once" in said and "Problems and news: 0" in said
    said = (await do("again"))[1]
    assert "KNS_Vote: 250 rows, complete" in said and "changed" not in said
    assert (await do("verify", "--pages", 20))[0] == 0


async def test_different_rows_with_one_key_are_named_and_the_table_isnt_complete(do, feed, sql):
    votes = feed.rows("KNS_Vote")
    votes.insert(99, votes[99] | {"Name": "אחרת"})
    code, said = await do("first")
    assert code == 0 and "KNS_Vote: 250 rows, NOT COMPLETE" in said
    assert "KNS_Vote 300: the feed has different rows with this key, and only one is kept. They differ in Name" in said
    votes[99], votes[100] = votes[100], votes[99]
    assert "changed" not in (await do("again"))[1], "whichever comes first"


async def test_a_page_that_stays_wrong_is_not_asked_for_eight_times(do, feed):
    feed.wrong = {n: httpx.Response(200, json={"@odata.count": 5, "value": [{"Id": 3}]}) for n in range(2, 12)}
    code, said = await do("first", "--table", "KNS_Vote")
    assert code == 1 and "a wrong page, 1 rows of 5, 3 times" in said and len(asked(feed, "KNS_Vote")) == 3


async def test_a_field_that_only_the_rows_have_is_held_back_too(do, feed, sql):
    for row in feed.rows("KNS_Vote"):
        row["Secret"] = "א"
    said = (await do("first"))[1]
    assert "- KNS_Vote, new fields, held back: Secret" in said and "250 rows, complete" in said
    assert await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ? 'Secret'""") == [(0,)]


async def test_a_new_archive_holds_back_what_nobody_has_seen(do, feed, sql):
    known = {"KNS_Vote": ["Id", "LastUpdatedDate"], "KNS_Position": ["Id", "Name", "LastUpdatedDate"]}
    said = (await do("first", known=known))[1]
    assert "- KNS_Vote, new fields, held back: Name" in said and "- KNS_Position" not in said.split("Problems")[0]
    assert await sql("""SELECT count(*) FROM feed."KNS_Vote" WHERE row ? 'Name'""") == [(0,)]


def test_a_person_saw_the_fields_of_every_table_that_may_be_read():
    assert KNOWN.keys() == MAY_READ and all(fields <= {*KNOWN[name]} for name, fields in LEFT_OUT.items())


@pytest.mark.parametrize(("value", "kept"), [
    ("ת.ז. 123456782, תודה", f"ת.ז. {SIGN}, תודה"), ("12345678-2", SIGN), ("1234\u200f56782", SIGN), ("123456782 וגם 123456782", f"{SIGN} וגם {SIGN}"),
    ("https://a.org/123456782 של 123456782", f"https://a.org/123456782 של {SIGN}"),
    *((same, same) for same in ("123456783", "1234567820", "0123456782", "12345678", "a/123456782.pdf", "\\\\fs\\a b\\123456782.doc", "")),
])
def test_a_number_that_can_be_an_identity_number(value, kept):
    assert without_numbers(value) == kept


async def test_an_identity_number_is_never_stored(do, feed, sql, tmp_path):
    number = "123456782"
    feed.add("KNS_Letters", 3, Path="Edm.String", FileNumber="Edm.String")
    for row in feed.rows("KNS_Letters"):
        row |= {"Path": f"https://a.org/{number}", "FileNumber": number}
    feed.rows("KNS_Letters")[0]["Name"] = f"מאת {number}"
    feed.rows("KNS_Vote")[0]["Name"] = f"{number}\0"
    path = saved_file(tmp_path, feed)
    all_said = (await do("tables"))[1] + (await do("file", path))[1]
    code, said = await do("first")
    assert code == 0 and "Name: a number like an identity number has a sign in its place in 1 rows" in said
    assert await sql("""SELECT row->>'Name', row->>'Path', row->>'FileNumber', changed_by_us FROM feed."KNS_Letters" WHERE id = 3""") == [
        (f"מאת {SIGN}", f"https://a.org/{number}", number, ["Name"])], "links and numbers of files stay"
    all_said += said
    said = (await do("again"))[1]
    assert "changed" not in said
    code, verified = await do("verify")
    assert code == 0, verified
    feed.rows("KNS_Letters")[0]["Name"] = f"עוד {number}"
    all_said += said + verified + (await do("again"))[1]
    feed.rows("KNS_Letters")[0]["Name"] = "בלי"
    said = (await do("again"))[1]
    assert "a sign in its place" not in said.split("KNS_Letters")[1].split("KNS_Position")[0] and number not in all_said + said
    assert await sql("SELECT row->>'Name' FROM archive.versions WHERE name = 'KNS_Letters' ORDER BY id") == [(f"מאת {SIGN}",), (f"עוד {SIGN}",)]
    assert await sql("SELECT count(*) FROM archive.problems WHERE what LIKE '%' || $1 || '%'", number) == [(0,)]


@pytest.mark.parametrize(("hours", "hour", "may"), [
    (None, 12, True), ((23, 6), 23, True), ((23, 6), 5, True), ((23, 6), 6, False), ((23, 6), 12, False), ((1, 5), 1, True), ((1, 5), 5, False)])
def test_the_hours(hours, hour, may):
    assert real.within(hours, hour) is may


async def test_it_asks_only_in_its_hours_and_goes_on_in_the_next(do, feed):
    times = iter([23, 23, 5, 6])
    code, said = await do("--hours", "23-6", "--pause", 3, "first", clock=lambda: datetime(2026, 1, 1, next(times)))
    assert code == 3 and "The hours are over" in said and "STOPPED" not in said and len(feed.asked) == 3 and set(do.waits) == {3}
    assert "Problems and news: 0" in said
    code, said = await do("first")
    assert code == 0 and "KNS_Vote: 250 rows, complete" in said


@pytest.mark.parametrize("wrong", [("--pause", "1"), ("--pause", "nan"), ("--hours", "5-5"), ("--hours", "23-24"), ("--hours", "5")])
async def test_a_shorter_pause_and_odd_hours_are_refused(do, feed, wrong):
    with pytest.raises(SystemExit):
        await do(*wrong, "first")
    assert feed.asked == []
