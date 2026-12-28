"""Photos of members and logos of parties: which licences we may use, and how one is credited.

The files come only from scripts/pictures.py. Each file was checked by AI against what its source says;
no person has compared the faces. Their bytes are in a table of their own (PictureFile), which only the
address of one picture reads: never a list, and nothing that is kept in memory.
"""

from .models import Picture
from .schemas import LogoOut, PhotoOut

# The only ones we use. The link comes from here, never from what a source says.
LICENCES: dict[str, str | None] = {
    "Public domain": None,
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    **{f"CC {kind} {version}": f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"
       for kind, versions in (("BY", ("2.0", "3.0", "4.0")), ("BY-SA", ("2.0", "3.0", "4.0"))) for version in versions},
}
# These don't ask for the author's name.
NAMELESS = {"Public domain", "CC0"}


def address(tag: str) -> str:
    """It changes with the picture, so a browser may keep what it got."""
    return f"/api/pictures/{tag}.webp"


def _credit(picture: Picture) -> dict:
    return {
        "address": address(picture.tag), "author": picture.author or None, "year": picture.year,
        "licence": picture.licence, "licence_url": LICENCES[picture.licence],
        "source": f"https://commons.wikimedia.org/?curid={picture.page}",
    }


def photo_out(picture: Picture | None) -> PhotoOut | None:
    return picture and PhotoOut(**_credit(picture))


def logo_out(picture: Picture) -> LogoOut:
    return LogoOut(**_credit(picture), width=picture.width, height=picture.height)
