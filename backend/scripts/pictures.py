"""Puts the approved photos of members and logos of parties in the database, in place of all that are there.

    python -m scripts.pictures --db golden_age FOLDER          # only checks the folder
    python -m scripts.pictures --db golden_age FOLDER --write

The folder isn't in the project: the repository is public. It has the WebP files, pictures.json (whose
work each one is) and approved.csv (the photos on the approved list: member, name, name of the file, file,
SHA-256 and licence). Each file was checked by AI against what its source says; no person has compared
the faces. One file more or less than is on the list, and nothing is written.
"""

import argparse
import asyncio
import csv
import hashlib
import json
import re
import struct
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import delete, select

from app.configuration import DatabaseSettings, settings
from app.db import DatabaseHandler
from app.models import Person, Picture, PictureFile
from app.people import HAS_PAGE
from app.parties import PARTIES
from app.pictures import LICENCES, NAMELESS
from scripts.target import add_target, confirm_target

# The database and its backups are small, and so is what the server may send.
LARGEST = 60_000
# As wide as a photo is shown on a profile and in the list: none is shown larger than it is.
SMALLEST = (160, 64)
LOGOS = {(party.key, place) for party in PARTIES for place in range(party.logos)}


class Wrong(Exception):
    """Something in the folder isn't as approved."""


def need(true: object, what: str) -> None:
    if not true:
        raise Wrong(what)


def size_of(body: bytes) -> tuple[int, int]:
    """Width and height of a plain WebP. Anything else is refused: an animation, or a file with more in it."""
    need(body[:4] == b"RIFF" and body[8:12] == b"WEBP" and struct.unpack("<I", body[4:8])[0] + 8 == len(body), "not a WebP file")
    at, size = 12, None
    while at < len(body):
        kind, length = body[at:at + 4], struct.unpack("<I", body[at + 4:at + 8])[0]
        data = body[at + 8:at + 8 + length]
        if kind == b"VP8 ":
            size = tuple(n & 0x3FFF for n in struct.unpack("<HH", data[6:10]))
        elif kind == b"VP8L":
            bits = struct.unpack("<I", data[1:5])[0]
            size = (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        else:
            need(kind in (b"VP8X", b"ALPH"), f"a WebP file with {kind!r} in it")
        at += 8 + length + length % 2
    need(size, "a WebP file without a picture")
    return size


def _files(folder: Path, about: dict, logo: bool) -> list[PictureFile]:
    files = []
    for name, sha in about["files"].items():
        need(re.fullmatch(r"[a-z0-9_-]+\.webp", name), f"{name}: not a name of a file here")
        body = (folder / name).read_bytes()
        need(hashlib.sha256(body).hexdigest() == sha, f"{name}: another file than the one in pictures.json")
        need(len(body) <= LARGEST, f"{name}: larger than {LARGEST} bytes")
        width, height = size_of(body)
        need(files or (width, height) == (about["width"], about["height"]), f"{name}: another size than in pictures.json")
        files.append(PictureFile(tag=sha[:32], body=body, logo=logo))
    return files


def _about(about: dict) -> dict:
    need(about["licence"] in LICENCES, f"{about['licence']}: not a licence we use")
    need(about["author"] or about["licence"] in NAMELESS, f"page {about['page']}: the licence asks for the author's name")
    return {
        "width": about["width"], "height": about["height"], "author": about["author"], "year": about["year"],
        "licence": about["licence"], "page": int(about["page"]), "source_sha256": about["source_sha256"],
        "read_on": date.fromisoformat(about["read_on"]),
    }


def read(folder: Path) -> tuple[list[Picture], list[PictureFile]]:
    said = json.loads((folder / "pictures.json").read_text())
    with (folder / "approved.csv").open(newline="") as lines:
        approved = [(int(row[0]), row[4].strip().lower(), row[5].strip()) for row in csv.reader(lines) if row]
    need(sorted(approved) == sorted((p["person"], p["source_sha256"], p["licence"]) for p in said["photos"]),
         "the photos in pictures.json are not the ones in approved.csv")
    logos = [(one["party"], one["place"]) for one in said["logos"]]
    need(len(logos) == len(set(logos)) and set(logos) == LOGOS, "the logos in pictures.json are not the ones in app/parties.py")
    pictures, files = [], []
    for one in said["photos"]:
        large, small = _files(folder, one, logo=False)
        for file, least in zip((large, small), SMALLEST, strict=True):
            need(min(size_of(file.body)) >= least, f"the photo of {one['person']}: smaller than it would be shown")
        pictures.append(Picture(person_id=one["person"], place=0, tag=large.tag, small_tag=small.tag, **_about(one)))
        files += large, small
    for one in said["logos"]:
        file, = _files(folder, one, logo=True)
        pictures.append(Picture(party=one["party"], place=one["place"], tag=file.tag, **_about(one)))
        files.append(file)
    need(len({file.tag for file in files}) == len(files), "the same picture twice")
    return pictures, files


async def main(folder: Path, write: bool) -> int:
    try:
        pictures, files = read(folder)
        handler = DatabaseHandler(DatabaseSettings(url=settings.database.url))
        try:
            async with handler.session() as db, db.begin():
                members = set(await db.scalars(select(Person.id).where(HAS_PAGE)))
                unknown = {p.person_id for p in pictures if p.person_id} - members
                need(not unknown, f"no such members in this database: {sorted(unknown)}")
                if write:
                    await db.execute(delete(Picture))
                    await db.execute(delete(PictureFile))
                    db.add_all(files)
                    await db.flush()
                    db.add_all(pictures)
        finally:
            await handler.dispose()
    except (Wrong, OSError, KeyError, ValueError, struct.error) as error:
        raise SystemExit(f"Nothing was written. {type(error).__name__}: {error}")
    photos = sum(p.person_id is not None for p in pictures)
    print(f"{photos} photos and {len(pictures) - photos} logos, {sum(len(f.body) for f in files)} bytes. "
          + ("Written." if write else "Nothing was written. To write them, add --write."))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_target(parser)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    confirm_target(options.db)
    sys.exit(asyncio.run(main(options.folder, options.write)))
