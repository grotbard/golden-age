"""How many values look like something private: an identity number, a phone number or an e-mail address.

It says the table, the field and the count, and never a value. Before a row is stored, a number in free
text that can be an identity number gets a sign in its place.
"""

import re
from collections import Counter

LOOKS_LIKE = {
    "an identity number": re.compile(r"(?<!\d)\d{8}[-/]?\d(?!\d)"),
    "a phone number": re.compile(r"(?<!\d)(?:0|\+?972[-\s.]?\(?0?)[2-9]\d?(?:[-\s.)]{0,2}\d){7}(?!\d)"),
    "an e-mail address": re.compile(r"[^\s@<>\"'(),;:]+@[^\s@<>\"'(),;:]+\.[^\s@<>\"'(),;:]{2,}"),
}
# A time of day with parts of a second has as many digits as a phone number.
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?")
# They have long numbers by nature, so they are counted apart.
LINK = re.compile(r"(?:https?://|www\.|\\\\)\S+", re.I)
ONLY_A_LINK = re.compile(r"\s*(?:(?:https?:)?//|www\.|/)\S*\s*|\s*(?:\\\\|[a-z]:\\).*|[^\s@]*[/\\][^\s@]*\.[a-z]\w{1,4}\s*", re.I | re.S)
# Signs without a width, which Hebrew text may have inside a number.
UNSEEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069]")

SIGN = "█"
_U = UNSEEN.pattern + "*"
NINE = re.compile(rf"(?<!\d)\d(?:{_U}\d){{7}}{_U}-?{_U}\d(?!{_U}\d)")
# Texts that are numbers, codes, times or addresses by nature.
NOT_FREE = re.compile(r"(?:I[Dd]|Number|Code|U[Rr][Ll]|Path|Date)$")


def _valid(number: str) -> bool:
    """By its check digit. One in ten passes by chance."""
    digits = [int(sign) * (1 + n % 2) for n, sign in enumerate(re.sub(r"\D", "", number))]
    return sum(d // 10 + d % 10 for d in digits) % 10 == 0


def without_numbers(value: str) -> str:
    """The same text, with a sign for what can be an identity number. Links and paths stay."""
    if ONLY_A_LINK.fullmatch(value):
        return value
    parts, at = [], 0
    for link in [*LINK.finditer(value), None]:
        end = link.start() if link else len(value)
        parts.append(NINE.sub(lambda found: SIGN if _valid(found[0]) else found[0], value[at:end]))
        if link:
            parts.append(link[0])
            at = link.end()
    return "".join(parts)


def hidden(row: dict, key: tuple[str, ...]) -> tuple[dict, list[str]]:
    """The row as it is stored, and the fields that we changed."""
    kept = {k: without_numbers(v) if isinstance(v, str) and k not in key and not NOT_FREE.search(k) else v for k, v in row.items()}
    return kept, sorted(k for k in row if kept[k] != row[k])


def looks(value: str) -> tuple[set[str], set[str]]:
    """What it looks like, outside of links and in them."""
    value = TIME.sub(" ", UNSEEN.sub("", value))
    text, links = ("", value) if ONLY_A_LINK.fullmatch(value) else (LINK.sub(" ", value), " ".join(LINK.findall(value)))
    return tuple({what for what, sign in LOOKS_LIKE.items() if sign.search(part)} for part in (text, links))


async def private(store) -> list[str]:
    """Of every text in every row, and in what rows said before."""
    texts, found, in_links = Counter(), Counter(), Counter()
    here = [row["tablename"] for row in await store.db.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'feed' ORDER BY 1")]
    queries = [(name, f'SELECT row FROM feed."{name}"', []) for name in here]
    queries += [(name, "SELECT row FROM archive.versions WHERE name = $1", [name]) for name in here]
    for name, query, args in queries:
        async with store.db.transaction():
            async for (row,) in store.db.cursor(query, *args, prefetch=1000):
                for field, value in row.items():
                    if isinstance(value, str):
                        texts[name, field] += 1
                        for tally, seen in zip((found, in_links), looks(value)):
                            tally.update((name, field, what) for what in seen)

    def lines(tally: Counter) -> list[str]:
        said = [f"- {name}.{field}: {', '.join(f'{tally[name, field, what]:,} like {what}' for what in LOOKS_LIKE if tally[name, field, what])}"
                f" (of {count:,})" for (name, field), count in sorted(texts.items()) if any(tally[name, field, what] for what in LOOKS_LIKE)]
        return said or ["- none"]

    return ["", f"What looks private, in {sum(texts.values()):,} texts of {len(texts)} fields. Never the values themselves:", *lines(found),
            "The same inside links and paths of files, which have long numbers by nature:", *lines(in_links)]
