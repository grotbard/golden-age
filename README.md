# golden-age · תור הזהב

Makes Israeli legislation accessible: every law passed by the Knesset, what it
changes in plain Hebrew, and whether it moves toward or away from **your** views.

## How a verdict is made

1. `scripts/ingest.py` imports the laws passed since the 25th Knesset from the
   Knesset's open OData feed.
2. `scripts/tag.py` asks Claude, once per law, which policy axes the law moves
   and in which direction, and what the law is about. Every tag must quote the official
   summary. An answer that fails a check goes back to Claude with what is wrong, up to three
   tries, and leaving a tag out is as good as correcting it. A law whose tag was left out like
   this is shown as partly analysed; without an accepted answer it stays unanalysed. Subject
   tags that a person set are never replaced.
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

## Laws that the High Court voided

The feed has no court rulings, so `backend/app/rulings.py` lists the known ones by
hand, each with its quote and the ruling's address at the court. The list may not be
complete. The import and the daily check copy it, and name an entry whose law isn't
stored. A void law isn't a repealed one: it has its own notice and its own group in
the visitor's results, and its end date is no longer shown.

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
with each member's dates of service and factions. It writes everything at once,
or nothing: any result it doesn't recognise stops it. Members are updated in place,
since their roles point to them. Totals are counted from the
recorded votes and never stored. The site shows counts only, never a score or a
ranking of a person.

## Members' roles

A member's page lists what they did in the Knesset and the government, in the feed's
words. Roles and factions from before the 25th Knesset are in closed sections, and open on the page of
someone who was a member only then. `/committees/:id` and `/ministries/:id` list everyone who
held a role there. The daily sync fills them, and so does `scripts.sync --roles`, which
reads nothing else. Until one of them ran, a profile says that the roles weren't loaded.

- `app/roles.py` reads and stores the feed's rows, one for one. A row it can't place is
  left out and named in the sync's report, and nothing is saved if more than 2% of the
  stored roles are gone at once.
- `app/role_history.py` turns rows into what the site shows: touching rows of one role are
  one period, and being on a committee is hidden for the time someone chaired it.
- Someone who held a role and was never a member of the Knesset is stored as a person, but
  isn't in the list of members and has no page.
- The feed gives each ministry a new number in every government. `SAME_MINISTRY` in
  `app/roles.py` says which names we treat as one ministry. The list was made by hand, and
  says of each join which decision of the government it was checked against, if any. A profile shows the name of
  that government, and the ministry's own page the latest one.
- `app/role_corrections.py` lists rows of the feed that we know to be wrong, with the source.
  Every report of the sync names them, and says when the feed has changed one. It also has the
  spelling mistakes that we correct in titles.
- A role in the government that starts on the first day of the 25th Knesset may be older,
  since the feed starts its rows anew with each Knesset. The site says so, unless we have the
  earlier row.
- Everyone who was ever a member is read too, since the first Knesset: their roles, their service
  and their factions. They have a page of a member, but make none of a committee or a ministry.
  A run reads them after everything else, if a week has passed: it takes over 200 pages of the
  feed and about nine minutes. If that fails, the run still succeeds and the next
  one tries again. The two reads have the same table and never change each other's rows.
- `earlier_service` and `earlier_factions` have the Knessets before the 25th. They are only for
  pages: who could vote on a day comes from `service_periods`, which starts with the 25th.
  `app/people.py` has the two conditions, `COULD_VOTE` and `HAS_PAGE`. Never use the second one
  where votes are counted.
- `/api/legislators` has the members since the 25th Knesset, and the list opens with it. `/api/members`
  has everyone, with only their Knessets and factions, for the menu of Knessets and the search by
  name. It is loaded after the first one, and the page never says "no results" before it came.
- `/api/roles/corrected` has the rows of `app/role_corrections.py` beside what the site shows and the
  source, with the corrected spelling and names of ministries, for the method page.
- A row from before the 25th Knesset without an end is left out and named in the report, and the
  database refuses it. One forgotten end would make someone of 1950 a minister of today.
- Of the provisional government of 1948, only the ministers are read. The feed counts it as
  Knesset 0 and government 0.
- We ask the feed only for a person's name. Everyone who stood in for a member of a committee has
  the same title, "מילוי מקום בוועדה", since we don't know who is a man and who is a woman.

## The archive of the Knesset's data

`archive/` keeps every table of the Knesset's public feed, row by row as the feed gives it, in a
database of its own on one computer. The site has no part in it and no address of it.

```bash
cd archive
../backend/.venv/bin/python archive.py --help
GOLDEN_TEST_POSTGRES=postgresql+asyncpg://golden:golden@localhost:5440 ../backend/.venv/bin/python -m pytest -q
```

- The tables and their fields come from the feed's own description, so nothing is typed in by hand.
- One request at a time, 1.5 seconds apart, and none while the site on the same computer asks the feed
  (`backend/app/feed_lock.py`). A refusal stops it. The feed's own failures are tried again after longer and longer waits.
- A page and the place after it are saved together, so a read can be stopped at any moment.
- When a row changes, what it said before goes to `archive.versions`. A row that disappears is marked, not deleted.
- Use only a table that the report calls complete: read to its end, with as many rows as the feed counted.
- `left_out.py` lists the tables that may be read, and what is never kept: fields about people, not their
  role, and two tables about lobbyists and their clients. The report begins with what is new in the feed.
- `private` counts what looks like an identity number, a phone number or an e-mail address, by table and field.
  It never shows a value.
- A field that is new in the feed is held back until a person looked at it (`seen`). `known_fields.json` has the
  fields that a person saw, for a new archive.
- In free text, a number of nine digits that passes the check digit of an identity number is stored as █. The
  report counts these rows.
- `verify` compares pages of five rows at random places with the feed. No question to the feed has an `or`.
- `--pause 3` waits longer, and `--hours 23-6` asks only at night.
- `dump.py --to ADDRESS --folder FOLDER --prove` writes a copy outside the repository, restores it into a
  database made for that, and compares every row.

## Photos of members and logos of parties

The photos come from Wikimedia Commons under free licences. Each file was checked by AI against what its
source says; no person has compared the faces. No picture or list of names is in this repository. The import reads them from a folder, whose files are described in
the script, and refuses all of it if one file is missing, added or changed:

```bash
.venv/bin/python -m scripts.pictures --db golden_age FOLDER          # only checks the folder
.venv/bin/python -m scripts.pictures --db golden_age FOLDER --write  # replaces every picture
```

- The bytes are in `picture_files`, which only `/api/pictures/<tag>.webp` reads, one at a time. Lists
  carry only that address. It changes with the picture, so browsers keep what they got for a year.
- Beside each photo are its author, year, licence and source. Links to licences come from
  `app/pictures.py`. Whoever has no photo gets the same empty frame.
- `app/parties.py` joins by hand the names one party had in the Knesset's feed. A name that isn't there
  is a label of its own.
- **Logos are off** until `GOLDEN_PARTY_LOGOS=true`; without it the names are written, and the server doesn't
  hand out the files. Many logos are trademarks, so the site's owner decides.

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
dates), votes, sessions, counts and roles. A step that fails changes nothing and the others go on.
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
.venv/bin/python -m scripts.sync --db golden_age --subjects   # only what each law is about, for its coloured tags
.venv/bin/python -m scripts.sync --db golden_age --roles   # only the roles people held, the earlier ones too, about 9 minutes; not a daily check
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

Each law has up to three topics, shown as coloured tags. They come from the Knesset's own subjects of
the law that it sets or amends directly. `app/subjects.py` stores those as they are, once a week or
with `scripts.sync --subjects`, and `app/domains.py` groups them into our eight, so a change in the
grouping needs no new read. Tags that a person gave come first. All names and colours are in
`frontend/src/lib/labels.ts`.

A ninth topic, women and gender equality, isn't taken from the Knesset's subjects.
`app/women_laws.py` lists its laws by hand, each by the rules in `app/our_topics.py`. They are read from
the code and not stored, so no sync changes them, and the topic doesn't count toward the three. The
report names laws that may belong to it, by their words or by the Knesset's committee on the status of
women, until each is in that file, as listed or as left out.

Most old laws have no summary. `app/old_laws.py` has our own explanations of some important ones, for
their pages only. They are read from the code too, and `app/explanations.py` keeps them apart from
summaries: not in the coverage numbers, the search, what the AI reads or anyone's results. Once the
Knesset publishes a summary, the page shows that one, and the report says to take ours out.

The Knesset also keeps a list of laws that says what became of each: in force, repealed, expired
or "נושן". `app/official_status.py` reads it once a week, or alone with `scripts.sync --statuses`.
Only a law that is the law itself has a status there, not an amendment. The page of an older law
shows it as the Knesset's word, with the day we read it. For the 25th Knesset on it is never shown.
The report lists where it differs from our own repeals, rulings and end dates, which it never changes.

The list of all 7,756 laws is loaded whole, so that no request says which laws someone looks at.
It is 187 KB gzipped (26 December 2026), and a test keeps it under 500 KB.

## Adding laws and subject tags through the API

A person can add a law before the Knesset's feed has it, and say what any law is about, with one to
three of eight fixed tags: `finance`, `commerce`, `social`, `health`, `education`, `justice`,
`security` and `interior`. `GET /api/domains` describes them, and `app/domains.py` defines them.
They are apart from the ten political topics: they never enter a result or an analysis.

These routes are off until the server has a key of at least 32 characters. Make one, put it in
`backend/.env` as `GOLDEN_SECURITY__ADMIN_KEY` (on a server, in its secret settings), and restart:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

| Request, with the key in `X-Admin-Key` | What it does |
| --- | --- |
| `POST /api/laws` | Adds a law. 409 if we have the bill, and then nothing changes |
| `PUT /api/laws/by-bill/{bill}/domains` | Replaces the tags of a law of any Knesset, also of one that isn't confirmed yet |
| `DELETE /api/laws/by-bill/{bill}` | Removes a law that was added by mistake. 409 if the feed has it: those are never deleted |

A law that was added is not confirmed. Visitors see it nowhere, and the daily sync ignores it. When
a read of the feed finds the bill, in any Knesset, everything about it comes from the feed, only the
tags stay, and the site shows it. The sync's report lists those that the feed still doesn't have.
The feed is read only by the sync or the import commands, so while neither runs, no law is confirmed.

One condition in `app/models.py` hides these laws from every query. The few that need them say so
with `ALSO_UNCONFIRMED`.

Required: `external_id` (the bill's number, as text), `title`, `term`, `source_url` (https, on
knesset.gov.il) and `domains`. Optional: `official_summary`, `committee`, `published_at`
(`YYYY-MM-DD`, the day in Israel) and `domains_by`: `person`, the default, or `ai` when AI chose the tags.
Tags of AI come after the Knesset's own subjects, and a later analysis may replace them.

```bash
curl -X POST http://localhost:8000/api/laws -H "X-Admin-Key: $KEY" -H "Content-Type: application/json" -d '{
  "external_id": "2299999", "title": "חוק לדוגמה, התשפ״ז-2026", "term": 25, "published_at": "2026-12-20",
  "source_url": "https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawBill.aspx?lawitemid=2299999",
  "domains": ["health", "finance"]}'
```

```
201 {"id":7757,"external_id":"2299999","title":"חוק לדוגמה, התשפ״ז-2026","term":25,"source_url":"https://main.knesset.gov.il/Activity/Legislation/Laws/Pages/LawBill.aspx?lawitemid=2299999","official_summary":null,"published_at":"2026-12-20","committee":null,"domains":["finance","health"],"domains_by":"person","confirmed":false}
```

The same request again:

```
409 {"detail":{"code":"law_exists","message":"We already have a law with this bill number. Nothing was changed.","id":7757,"external_id":"2299999","confirmed":false}}
```

Setting the tags, with `{"domains": ["social"]}`, answers 200 with the law. With an unknown tag,
`{"domains": ["sport"]}`, and with a repeated one, `{"domains": ["health", "health"]}`:

```
422 {"detail":{"code":"invalid_request","message":"Nothing was saved: the request isn't valid.","problems":[{"field":"domains.0","message":"This tag isn't known.","allowed":["finance","commerce","social","health","education","justice","security","interior"]}]}}
422 {"detail":{"code":"invalid_request","message":"Nothing was saved: the request isn't valid.","problems":[{"field":"domains","message":"A tag is there more than once."}]}}
```

A new law with several mistakes, `{"external_id": "abc", "title": " ", "term": 25, "source_url":
"https://example.com/", "published_at": "2026-02-30"}`:

```
422 {"detail":{"code":"invalid_request","message":"Nothing was saved: the request isn't valid.","problems":[{"field":"domains","message":"This is required."},{"field":"external_id","message":"This isn't a bill number of the Knesset, such as \"2207654\"."},{"field":"title","message":"This is empty."},{"field":"source_url","message":"This must be an https address on knesset.gov.il."},{"field":"published_at","message":"This must be a date that exists, as YYYY-MM-DD."}]}}
```

Without the right key, for a bill we don't have, and when the server has no key:

```
401 {"detail":{"code":"wrong_key","message":"The header X-Admin-Key is missing or wrong."}}
404 {"detail":{"code":"law_not_found","message":"We don't have a law with this bill number."}}
503 {"detail":{"code":"writes_off","message":"The server has no admin key of at least 32 characters, so this is off."}}
```

`scripts/submit.py` has Claude choose the tags, sends the law to `POST /api/laws` and says what the API
answered. The file holds the fields above, without `domains`; `official_summary` is needed here. When the
summary doesn't settle what the law is about, nothing is sent and it says what is missing. It uses this
machine's `claude auth login`, never an API key. The API's address and key come from
`GOLDEN_PUBLIC_API_URL` and `GOLDEN_SECURITY__ADMIN_KEY`:

```bash
.venv/bin/python -m scripts.submit law.json
```

After ten wrong keys in a minute, more wrong ones get 429. The right one always works. Errors never
repeat what was sent. Send the key only in the header: addresses are written to the server's log.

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
`tests/test_postgres.py` is skipped unless `GOLDEN_TEST_POSTGRES` names a server; it makes and
removes a database of its own there.

For Google sign-in, create a Web OAuth client with the redirect URI
`http://localhost:8000/api/auth/google/callback` and fill in `GOLDEN_GOOGLE__*`.
Without them, or without all of `GOLDEN_OPERATOR__*`, `/login` says that sign-in isn't
available yet. Requests that change
something are accepted only from `GOLDEN_FRONTEND_URL` and `GOLDEN_PUBLIC_API_URL`,
so both must be the addresses that visitors really use.

Answers are kept in an account only after consent, and encrypted (`app/sealing.py`). That needs
`GOLDEN_SECURITY__ANSWERS_KEY` and all of `GOLDEN_OPERATOR__*`; `app/consent.py` has the text people
agree to. The names of all tables about citizens begin with `citizen`.

Accounts are only for people aged 18 and over. When the site's owner learns that one belongs to someone
younger, the owner deletes it by hand, with `psql` in a terminal of their own and never through an AI agent.
This also keeps a restored backup from bringing it back. It must say `INSERT 0 1`; any other number means
that another account has the same address, or none has, so run `ROLLBACK;` instead of `COMMIT;`:

```sql
BEGIN;
WITH gone AS (DELETE FROM citizens WHERE email = 'address@example.com' RETURNING id)
INSERT INTO citizen_deletions (citizen_id, what, deleted_at) SELECT id, 'account', now() FROM gone;
COMMIT;
```

The home page explains the site with one law. Set `GOLDEN_EXAMPLE_BILL` to the
Knesset bill id of an analysed law to choose it; without one the page has no example.

### On Render

`render.yaml` describes the site there: a free web service, and the smallest paid database at $6 a
month plus $0.30 for 1 GB. The free database would be deleted after 30 days.

- **Deploys are started by hand,** after a backup of the database, since a deploy also migrates it.
- **The service sleeps** when nobody visits, so the first visit after a quiet time takes up to a minute.
- **The large lists are kept ready** in memory, and built again when the service starts or the data
  changes. The database notices the change by itself (`app/kept.py`), so a load needs no restart. A
  migration that adds a table must give it the trigger of migration 0019; a test checks.
- **The daily sync is off,** for the same reason. The footer says when the laws were last checked, and
  after two days that new laws may be missing.
- **Load the laws' data only with `scripts/load.py`.** It leaves the accounts there as they are, and
  undoes everything if their number changes. A plain `pg_restore --clean` deletes every account, also
  when only the data of the account tables was left out of the dump.
- **Before restoring a backup** stop the site's service: a site that is asleep has no connection, so the
  command can't notice it. **After restoring** run `scripts/after_restore.py`, before the site uses the restored
  database. Until then the site keeps the accounts closed there by itself. Also when only the address of
  the database changes: then run it with `--only-moved`.
- **No copy with accounts may be kept longer than 7 days,** since the notice to citizens says so.
- **Sign-in is off** without the Google settings, and the site then doesn't offer it.
- **Search engines are asked to stay out** by `GOLDEN_NOINDEX`, until the site is announced.

Tagging always runs on a machine signed in to Claude Code, never on the server.

## Not built yet

- Government decisions (the data model has a source type for them; no importer).
- Other opt-in profile sources, such as social networks.
- Human review of the AI tags.
