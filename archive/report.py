"""What the archive has, and what of it can be relied on."""

from feed import ISRAEL
from reads import pages_of
from store import Store

# Fewer rows say little about the size of thousands.
ENOUGH = 500
PROBLEMS = 20


def _size(count: float) -> str:
    return f"{count / 1e9:.2f} GB" if count >= 1e9 else f"{count / 1e6:.1f} MB"


def _day(at) -> str:
    return f"{at.astimezone(ISRAEL):%d.%m.%Y %H:%M}"


async def report(store: Store) -> list[str]:
    db, lines, look = store.db, [], []
    total = expected = 0
    unmeasured, pages = [], 0
    for table in await db.fetch("SELECT * FROM archive.tables ORDER BY name"):
        name, out = table["name"], store.left_out.get(table["name"], frozenset()) | {*table["new_fields"]}
        if name not in store.may_read and not table["gone_since"]:
            look.append(f"{name}, NOT LET IN and not read. Its fields: {', '.join(table['fields'])}")
        if not await db.fetchval("SELECT to_regclass($1) IS NOT NULL", f'feed."{name}"'):
            continue
        here, gone, size = await db.fetchrow(
            f'SELECT count(*) FILTER (WHERE gone_since IS NULL), count(gone_since), pg_total_relation_size($1::regclass) FROM feed."{name}"', f'feed."{name}"')
        sums = await db.fetchrow(
            "SELECT coalesce(sum(changed), 0) AS changed, coalesce(sum(silent), 0) AS silent, coalesce(sum(returned), 0) AS returned,"
            " count(*) FILTER (WHERE kind IN ('all', 'file') AND ended_at IS NOT NULL) AS whole,"
            " max(ended_at) FILTER (WHERE kind <> 'sample') AS last, bool_or(ended_at IS NULL AND kind = 'all') AS open FROM archive.passes WHERE name = $1", name)
        # Only the same row again: with rows that differ, the table isn't complete.
        repeated = await db.fetchval(
            "SELECT repeated FROM archive.passes WHERE name = $1 AND kind = 'all' AND ended_at IS NOT NULL ORDER BY id DESC LIMIT 1", name) or 0
        counted, at = table["counted"], table["counted_at"]
        if table["gone_since"]:
            state = f"the feed doesn't name it any more since {_day(table['gone_since'])}"
        elif table["missing_at"]:
            state = f"nothing at its address on {_day(table['missing_at'])}"
        elif name not in store.may_read:
            state = "not let in any more"
        elif counted is None:
            state = "not begun"
        elif not sums["whole"]:
            state = f"NOT COMPLETE, {here:,} of {counted:,} rows"
        elif here + repeated == counted:
            state = f"complete on {_day(at)}"
        else:
            state = f"NOT COMPLETE, the feed had {counted:,} rows on {_day(at)}"
        line = f"{name}: {here:,} rows, {state}"
        if sums["whole"] and sums["open"]:
            line += ", being read again"
        if sums["last"]:
            line += f", last read {_day(sums['last'])}"
        for what, count in (("changed", sums["changed"]), ("of them without a new date", sums["silent"]), ("came back", sums["returned"]), ("came twice and are kept once", repeated), ("gone", gone)):
            if count:
                line += f", {count:,} {what}"
        if table["held_back"]:
            line += f". {table['held_back']:,} SEEMED GONE AT ONCE, none was marked. If they really are: `gone --table {name} --rows {table['held_back']}`"
        lines.append(line)
        if table["new_fields"]:
            look.append(f"{name}, new fields, held back: {', '.join(table['new_fields'])}")
        if table["got"]:
            fields, got = set(table["fields"]) - out, set(table["got"])
            if fields - got:
                lines.append(f"  not in any row yet: {', '.join(sorted(fields - got))}. `again --table {name}` asks for them")
            if got - fields:
                lines.append(f"  not in the feed's description: {', '.join(sorted(got - fields))}")
        for field, count in await db.fetch(f'SELECT f, count(*) FROM feed."{name}", unnest(changed_by_us) f GROUP BY f ORDER BY f'):
            lines.append(f"  {field}: a number like an identity number has a sign in its place in {count:,} rows")
        total += size
        pages += pages_of(counted) if counted is not None else 0
        if here + gone >= ENOUGH:
            each = size / (here + gone)
            whole = max(each * (counted or 0), size)
            expected += whole
            lines.append(f"  {each:,.0f} bytes a row with its index, {_size(whole)} for all of it")
        else:
            expected += size
            if (counted or 0) > here + gone:
                unmeasured.append(name)
    left_out = [f"{name}: {', '.join(sorted(fields))}" for name, fields in store.left_out.items() if fields]
    seconds, read = await db.fetchrow("SELECT coalesce(sum(seconds), 0), coalesce(sum(pages), 0) FROM archive.passes WHERE seconds > 0")
    lines += ["", f"Left out: {'; '.join(left_out) or 'no field'}", f"Never asked for: {', '.join(sorted(store.never)) or 'no table'}",
              f"Size: {_size(total)} now, about {_size(expected)} when everything is read, without earlier versions of rows"]
    if unmeasured:
        lines.append(f"Too few rows to say how large they will be: {', '.join(unmeasured)}")
    if read:
        lines.append(f"Time: {read:,} pages at {seconds / read:.1f} s each with the pause. All of it is {pages:,} pages, about {pages * seconds / read / 3600:.1f} hours")
    problems = await db.fetch("SELECT * FROM archive.problems ORDER BY at DESC")
    lines.append(f"Problems and news: {len(problems)}")
    lines += [f"- {_day(row['at'])} · {row['what']}" for row in problems[:PROBLEMS]]
    if look:
        lines = ["A PERSON MUST LOOK: is this about private people? The answer goes into left_out.py. For new fields: `seen --table NAME`:", *(f"- {one}" for one in look), "", *lines]
    return lines
