# golden-age · תור הזהב

Makes Israeli legislation accessible: every law passed by the Knesset, what it
changes in plain Hebrew, and whether it moves toward or away from **your** views.

## How a verdict is made

1. `scripts/ingest.py` imports the laws passed since the 25th Knesset from the
   Knesset's open OData feed.
2. `scripts/tag.py` asks Claude, once per law, which policy axes the law moves
   and in which direction. Every tag must quote the official summary; tags whose
   quote is not found there are recorded as rejected, and the law is shown as
   partly analysed.
3. The user answers ten statements (`backend/app/axes.py`).
4. An open formula (`frontend/src/lib/verdict.ts`) compares the two in the browser.

Views are never sent to an AI provider. Without an account they stay in the
browser; signed-in users can choose to save them, and can delete them any time.
Google sign-in provides identity only: Google does not share political views.

Several people may share a computer. Signing in never uploads the answers kept in
the browser, and never shows them as the account's until its owner says they are
(`frontend/src/lib/browserViews.ts`). Deleting the account needs a sign-in from the
last ten minutes. Errors that could hold someone's views are logged without values.

## Repealed laws

The feed doesn't say when a later law repeals an earlier one, so
`backend/app/repeals.py` lists the known repeals, each with its published text.
The import copies the list, and prints how many laws wait for a check
(`repeal_reviews`): those with "ביטול" in the title, and every law of a newer
Knesset. A title alone never marks a law as repealed. A repeal read by AI says so
on the site until a person has confirmed it. Later amendments are not tracked, and
end dates only partly, so the site never says that a law is in force.

## Laws with an end date

`backend/app/known_validity.py` lists what each official summary says about the
law's end, found by reading it twice, separately. The import checks every entry: the
quote must be in the summary word for word, and the date must be in the quote. A wrong
entry stops the import; a summary that changed puts its law back on the list to read.
An end given as a duration is shown as "for a limited time", and no date is ever worked
out from it.

An entry can come from the published law instead, with its link, when someone has read
it. Nothing can check that quote automatically.

An extension is linked to the law that set the previous end only when that law is
certain. Otherwise the entry says why it isn't. `KNOWN_OUTCOMES`, in the same file,
lists the later laws that made a temporary one permanent or set a new arrangement
after it. We can miss one whose summary doesn't mention the earlier law.

`.venv/bin/python -m scripts.end_dates` prints what a person has to check: the laws on
which the two readings differed, every analysed law past its date, 20 random others,
and the laws not read yet. It only reads.

## How each member voted

`scripts/votes.py` imports the final vote on every stored law, member by member,
with each member's dates of service and factions. It replaces everything at once,
or nothing: any result it doesn't recognise stops it. Totals are counted from the
recorded votes and never stored. The site shows counts only, never a score or a
ranking of a person.

## The trends page

`/trends` shows seven charts about the 25th Knesset. `backend/app/trends.py` defines
every number once, as a set of laws: a bar shows the size of the set, and its link
opens the set itself. The exception is private bills that never became laws. The site
doesn't store those, only their counts; the submitted ones link to the feed query.
The chart of temporary laws counts each law as it was passed, and says that AI found
the time limits until a person has confirmed every entry behind it.

The page loads all the lists at once, so opening one from it doesn't tell the
server which. Reloading a list, or opening a shared link to it, does send its address.
A new Knesset joins the monthly chart after six full months.

Three imports feed it: `scripts.votes`, `scripts.sessions` (the dates of the Knesset's
sessions) and `scripts.bills` (the private bill counts). Run them again after new laws are imported.

## The daily sync

The API can keep itself up to date with the Knesset's feed. This is off unless both
settings are there, and the second one names the database the API is connected to:

```
GOLDEN_SYNC__ENABLED=true
GOLDEN_SYNC__DATABASE=golden_age
```

It checks when the API starts and every hour, and runs when the last run is over 20 hours
old. After failures it waits 1, 2, 4 and then 8 hours. Only one run at a time can write,
whatever started it. The site works as usual while it runs and when it fails.

A run reads everything first and then writes in steps: laws, our own lists (repeals and end
dates), votes, sessions and counts. A step that fails changes nothing and the others go on.
Every run is a row in `sync_runs`. Members' results need a request per vote, so only those of
new and changed votes are read, and a seventh of the others each day.

The sync never deletes a law. One that is gone from the feed is marked, and if more than 1%
are gone at once the run fails. It also never decides that a law repeals another or ends:
the site says that a new law wasn't checked yet until a person adds it to both
`app/repeals.py` and `app/known_validity.py`. When a summary changes and the words we quoted
are gone, the end date and its chain stay, the page names the previous summary, and the law
waits to be read again. The report says what waits for a person:

```bash
cd backend
.venv/bin/python -m scripts.sync --db golden_age   # run now, about 4 minutes
.venv/bin/python -m scripts.sync --report          # print the last report again
```

### Older Knessets

The names, dates, summaries and documents of laws are for every Knesset. Everything else (votes,
repeals, end dates, analyses, the charts) is for the 25th on: `app/covered.py` and
`frontend/src/lib/covered.ts` say so in one place each. Nobody has checked what became of an
older law, so its page says that, and a visitor's results never count it.

After everything else is saved, a daily run reads four older Knessets, those that wait longest,
so each is read about once a week. Each is saved on its own, and a failure costs only that one.
The first import reads all of them in a row, and goes on from where it stopped if run again:

```bash
.venv/bin/python -m scripts.sync --db golden_age --older
```

The list of all 7,756 laws is loaded whole, so that no request says which laws someone looks at.
It is 166 KB gzipped (26 December 2026), and a test keeps it under 500 KB.

## Stack

FastAPI, async SQLAlchemy, Alembic and PostgreSQL; React, TypeScript, Vite and
Tailwind (Hebrew, RTL). Settings are typed in `backend/app/configuration/main.py`
as `GOLDEN_<GROUP>__<FIELD>`.

## Getting started

```bash
./setup.sh          # venv, dependencies, backend/.env
./db.sh start       # Postgres on port 5434
cd backend
.venv/bin/alembic -x db=golden_age upgrade head
.venv/bin/python -m scripts.ingest --db golden_age            # free, under a minute
.venv/bin/python -m scripts.tag --db golden_age --limit 20    # uses your `claude auth login`, never an API key
.venv/bin/uvicorn app.main:app --reload
cd ../frontend && npm run dev                 # http://localhost:5173
```

`.venv/bin/python -m scripts.votes --db golden_age` fetches the votes, in about
two minutes.

Commands that write ask for the database's name and stop unless it is the one in
the settings (`GOLDEN_DB__URL`), so nothing is written to the wrong database by
accident. The API migrates on startup only when `GOLDEN_RUN_MIGRATIONS` is set;
otherwise it logs the command to run.

The name is all that is compared, so never call a test database `golden_age`.

There is no default address. Without `GOLDEN_DB__URL`, the API, every script and
Alembic stop before connecting. `setup.sh` writes it to `backend/.env`, pointing to
`golden_age`. A second worktree should use its own database: create one
(`createdb -h localhost -p 5434 -U golden golden_age_dev`) and change the name there.

Tests: `.venv/bin/python -m pytest -q` in `backend`; `npm run typecheck && npm test` in `frontend`.

For Google sign-in, create a Web OAuth client with the redirect URI
`http://localhost:8000/api/auth/google/callback` and fill in `GOLDEN_GOOGLE__*`.
Without them `/login` says that sign-in isn't available yet. Requests that change
something are accepted only from `GOLDEN_FRONTEND_URL` and `GOLDEN_PUBLIC_API_URL`,
so both must be the addresses that visitors really use.

The home page explains the site with one law. Set `GOLDEN_EXAMPLE_BILL` to the
Knesset bill id of an analysed law to choose it; without one the page has no example.

`render.yaml` deploys the app to Render; run the ingest and tag scripts against
its database afterwards. Tagging always runs on a machine signed in to Claude
Code, never on the server.

## Not built yet

- Government decisions (the data model has a source type for them; no importer).
- Other opt-in profile sources, such as social networks.
- Human review of the AI tags.
