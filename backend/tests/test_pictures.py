"""Only approved pictures, each from its own address, and never in a list."""
import csv
import hashlib
import json
import struct
from datetime import date

import pytest
from sqlalchemy import func, select, update

from app.configuration import settings
from app.models import EarlierService, FactionMembership, Person, Picture, PictureFile, ServicePeriod
from app.parties import PARTIES, party_of
from app.pictures import LICENCES, NAMELESS
from scripts import pictures as script


def webp(n: int, width: int = 128, height: int = 128) -> bytes:
    """The smallest file with a size in it. `n` makes it another one."""
    data = b"\x2f" + struct.pack("<I", (width - 1) | (height - 1) << 14) + bytes([n, 0, 0])
    return b"RIFF" + struct.pack("<I", 12 + len(data)) + b"WEBPVP8L" + struct.pack("<I", len(data)) + data


@pytest.fixture
def folder(tmp_path):
    counter = iter(range(1, 250))

    def put(name, size=128):
        body = webp(next(counter), size, size)
        (tmp_path / name).write_bytes(body)
        return hashlib.sha256(body).hexdigest()

    about = {"author": "A", "year": "2020", "licence": "CC BY 4.0", "page": 7, "read_on": "2026-12-28"}
    photos = [{"person": n, "files": {f"{n}-large.webp": put(f"{n}-large.webp", 320), f"{n}-small.webp": put(f"{n}-small.webp")},
               "source_sha256": f"{n:064x}", "width": 320, "height": 320, **about} for n in (1, 2)]
    logos = [{"party": key, "place": place, "files": {f"{key}-{place}.webp": put(f"{key}-{place}.webp")},
              "source_sha256": "0" * 64, "width": 128, "height": 128, **about} for key, place in sorted(script.LOGOS)]
    (tmp_path / "pictures.json").write_text(json.dumps({"photos": photos, "logos": logos}))
    with (tmp_path / "approved.csv").open("w", newline="") as out:
        csv.writer(out).writerows([p["person"], "name", "file", "raw", p["source_sha256"], p["licence"]] for p in photos)
    return tmp_path


def change(folder, edit):
    said = json.loads((folder / "pictures.json").read_text())
    edit(said)
    (folder / "pictures.json").write_text(json.dumps(said))


@pytest.fixture
async def shown(db, folder):
    """Two members, one with a photo, and the logos."""
    for id_ in (1, 2):
        db.add(Person(id=id_, first_name="דנה", last_name=str(id_), service=[ServicePeriod(id=id_, start_date=date(2022, 11, 15), end_date=date.max)],
                      factions=[FactionMembership(id=id_, faction_id=9, faction_name='רע"ם', term=25, start_date=date(2022, 11, 15), end_date=date.max)]))
    pictures, files = script.read(folder)
    db.add_all(files)
    await db.flush()
    db.add_all(p for p in pictures if p.person_id != 2)
    await db.commit()


async def test_lists_have_only_an_address_that_a_browser_may_keep(client, shown):
    first, second = (await client.get("/api/legislators")).json()
    assert second["small_photo"] is None and second["photo_year"] is None
    assert first["photo_year"] == "2020"
    answer = await client.get(first["small_photo"])
    assert answer.content == webp(2)
    assert answer.headers["content-type"] == "image/webp" and answer.headers["x-content-type-options"] == "nosniff"
    assert "immutable" in answer.headers["cache-control"]


async def test_the_list_of_everyone_has_them_too_also_for_who_left_long_ago(client, db, shown):
    await db.execute(update(Picture).where(Picture.person_id == 1).values(person_id=3))
    db.add(Person(id=3, first_name="דנה", last_name="3"))
    await db.flush()
    db.add(EarlierService(id=3, person_id=3, term=8, start_date=date(1974, 1, 21), end_date=date(1977, 6, 13)))
    await db.commit()
    everyone = {m["id"]: m for m in (await client.get("/api/members")).json()}
    assert everyone[1]["small_photo"] is None and everyone[1]["photo_year"] is None
    assert everyone[3]["photo_year"] == "2020" and (await client.get(everyone[3]["small_photo"])).content == webp(2)
    # Everything else about a photo is only on their page.
    assert set(everyone[3]) == {"id", "first_name", "last_name", "knessets", "small_photo", "photo_year"}
    assert (await client.get("/api/legislators/3")).json()["photo"]["author"] == "A"


async def test_a_profile_says_whose_photo_it_is(client, shown):
    photo = (await client.get("/api/legislators/1")).json()["photo"]
    assert photo.pop("address").endswith(".webp")
    assert photo == {"author": "A", "year": "2020", "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/",
                     "source": "https://commons.wikimedia.org/?curid=7"}
    assert (await client.get("/api/legislators/2")).json()["photo"] is None


async def test_no_logo_leaves_the_server_unless_the_owner_said_yes(client, db, shown, monkeypatch):
    tag = await db.scalar(select(Picture.tag).where(Picture.party == "likud"))
    parties = (await client.get("/api/parties")).json()
    assert len(parties) == len(PARTIES) and not any(p["logos"] for p in parties)
    assert (await client.get(f"/api/pictures/{tag}.webp")).status_code == 404
    monkeypatch.setattr(settings, "party_logos", True)
    logos = {p["name"]: len(p["logos"]) for p in (await client.get("/api/parties")).json()}
    assert logos == {party.name: party.logos for party in PARTIES} and logos['חד"ש-תע"ל'] == 2
    assert (await client.get(f"/api/pictures/{tag}.webp")).status_code == 200


@pytest.mark.parametrize("tag", ["f" * 32, "x", "../../etc/passwd", "F" * 32])
async def test_other_addresses_have_nothing_that_is_kept(client, tag):
    answer = await client.get(f"/api/pictures/{tag}.webp")
    assert answer.status_code in (404, 422) and "immutable" not in answer.headers.get("cache-control", "")


def test_one_label_for_one_party():
    names = [name for party in PARTIES for name in party.factions]
    assert len(names) == len(set(names)) and len({p.name for p in PARTIES}) == len(PARTIES)
    assert party_of('הרשימה הערבית המאוחדת - רע"ם') == party_of('רע"ם') == 'רע"ם'
    # Never by guessing.
    assert party_of("הליכוד החדש") == "הליכוד החדש"


def test_licences_are_free_ones_with_a_link():
    assert {name for name, link in LICENCES.items() if not link} == {"Public domain"}
    assert NAMELESS <= set(LICENCES)
    assert LICENCES["CC BY-SA 2.0"] == "https://creativecommons.org/licenses/by-sa/2.0/"
    assert not any("NC" in name or "ND" in name for name in LICENCES)


def _other_file(folder):
    (folder / "1-large.webp").write_bytes(webp(249, 320, 320))


def _svg(folder):
    body = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    (folder / "1-large.webp").write_bytes(body)
    change(folder, lambda said: said["photos"][0]["files"].update({"1-large.webp": hashlib.sha256(body).hexdigest()}))


def _small(folder):
    body = webp(248, 150, 150)
    (folder / "1-large.webp").write_bytes(body)
    change(folder, lambda said: (said["photos"][0].update(width=150, height=150), said["photos"][0]["files"].update({"1-large.webp": hashlib.sha256(body).hexdigest()})))


WRONG = {
    "another file": _other_file,
    "not a WebP": _svg,
    "a photo nobody approved": lambda f: change(f, lambda s: s["photos"][0].update(source_sha256="f" * 64)),
    "of another member": lambda f: change(f, lambda s: s["photos"][0].update(person=3)),
    "one missing": lambda f: change(f, lambda s: s["photos"].pop()),
    "a logo missing": lambda f: change(f, lambda s: s["logos"].pop()),
    "another licence": lambda f: change(f, lambda s: s["photos"][0].update(licence="CC BY-NC 4.0")),
    "another size": lambda f: change(f, lambda s: s["photos"][0].update(width=300)),
    "smaller than it is shown": _small,
    "no author": lambda f: change(f, lambda s: s["photos"][0].update(author="")),
    "a file outside": lambda f: change(f, lambda s: s["photos"][0].update(files={"../a.webp": "0" * 64, "b.webp": "0" * 64})),
}


@pytest.mark.parametrize("what", WRONG)
def test_a_folder_that_is_not_as_approved_is_refused(folder, what):
    script.read(folder)
    WRONG[what](folder)
    with pytest.raises(script.Wrong):
        script.read(folder)


async def test_an_import_replaces_all_or_nothing(db, shown, folder, monkeypatch):
    class Same:
        """The test's own database."""
        def __init__(self, _): ...
        def session(self): return db_again()
        async def dispose(self): ...

    from app.db import get_db_handler
    db_again = get_db_handler().session
    monkeypatch.setattr(script, "DatabaseHandler", Same)
    count = lambda: db.scalar(select(func.count()).select_from(Picture))  # noqa: E731
    before = await count()
    await script.main(folder, write=False)
    assert await count() == before
    await script.main(folder, write=True)
    assert await count() == before + 1 and await db.scalar(select(func.count()).select_from(PictureFile)) == 4 + len(script.LOGOS)
    # Photos of someone who isn't in this database: nothing of it is written.
    await db.delete(await db.get(Person, 2))
    await db.commit()
    with pytest.raises(SystemExit, match="no such members"):
        await script.main(folder, write=True)
    assert await count() == before + 1
