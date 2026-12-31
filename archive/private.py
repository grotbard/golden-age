"""How many values look like something private: an identity number, a phone number or an e-mail address.

It says the table, the field and the count, and never a value.
"""

import re
from collections import Counter

LOOKS_LIKE = {
    "an identity number": re.compile(r"(?<!\d)\d{8}[-/]?\d(?!\d)"),
    "a phone number": re.compile(r"(?<!\d)(?:0|\+?972[-\s.]?\(?0?)[2-9]\d?(?:[-\s.)]{0,2}\d){7}(?!\d)"),
    "an e-mail address": re.compile(r"[^\s@<>\"'(),;:]+@[^\s@<>\"'(),;:]+\.[^\s@<>\"'(),;:]{2,}"),
}
# They have long numbers by nature, so they are counted apart.
LINK = re.compile(r"(?:https?://|www\.|\\\\)\S+", re.I)
ONLY_A_LINK = re.compile(r"\s*(?:(?:https?:)?//|www\.|\\\\|/|[a-z]:\\).*|[^\s@]*[/\\][^\s@]*\.[a-z]\w{1,4}\s*", re.I | re.S)
# Signs without a width, which Hebrew text may have inside a number.
UNSEEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def looks(value: str) -> tuple[set[str], set[str]]:
    """What it looks like, outside of links and in them."""
    value = UNSEEN.sub("", value)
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
