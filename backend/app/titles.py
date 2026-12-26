"""Compares the names of laws. The Knesset writes the same name in several ways."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping

REPEALS = "(ביטול)"

# The Hebrew year and the other one: ', התשפ"ז–2026'.
_YEAR = re.compile(r"[,\s]*ה?תש[א-ת\"]*\s*-\s*\d{4}\s*$")
_ALIKE = str.maketrans({
    **dict.fromkeys("׳’‘`´", "'"),
    **dict.fromkeys("״“”„", '"'),
    **dict.fromkeys("–—־‑‒−", "-"),
    **dict.fromkeys("\u200e\u200f\u202a\u202b\u202c", None),
})


def plain_name(title: str) -> str:
    """The name without its year, and with marks and spaces made alike."""
    name = title.translate(_ALIKE).replace("''", '"')
    name = _YEAR.sub("", " ".join(name.split()))
    return re.sub(r"\s*-\s*", "-", name).strip(" ,")


def repealed_name(title: str) -> str | None:
    """The name of the law that this one repeals by its own name, if it has that form."""
    name = plain_name(title)
    return name.removesuffix(REPEALS).strip(" ,") if name.endswith(REPEALS) else None


def same_name_repeals(repealing: Mapping[int, str], laws: Iterable[tuple[int, str]]) -> dict[int, list[int]]:
    """{law named "… (ביטול)": the laws that have that name}. Only names: it proves no repeal."""
    named = defaultdict(list)
    for id_, title in laws:
        named[plain_name(title)].append(id_)
    return {
        id_: [law for law in named.get(name, []) if law != id_]
        for id_, title in repealing.items()
        if (name := repealed_name(title))
    }
