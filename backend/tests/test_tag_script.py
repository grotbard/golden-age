"""Runs the tagging script against a fake `claude` command."""

import json
import os
import re
import sys

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app import claude_cli
from app.axes import ANALYSIS_VERSION
from app.db import get_db_handler
from app.knesset import write_laws
from app.models import Decision
from scripts import tag as tag_script

from .test_laws import BILL

QUOTE = "קצבת הנכות"

# Logs how it was called, then answers from replies.json (the last one repeats).
FAKE = """#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
prompt = "" if "auth" in sys.argv else sys.stdin.read()
with open(here + "/calls.jsonl", "a") as f:
    f.write(json.dumps(dict(argv=sys.argv[1:], env=dict(os.environ), prompt=prompt,
                            files=os.listdir("."))) + "\\n")
if "auth" in sys.argv:
    print(open(here + "/auth.json").read())
    sys.exit()
replies = json.load(open(here + "/replies.json"))
reply = replies.pop(0) if len(replies) > 1 else replies[0]
json.dump(replies or [reply], open(here + "/replies.json", "w"))
if reply == "hang":
    time.sleep(30)
print(reply if isinstance(reply, str) else json.dumps(reply))
"""


def answer(quote=QUOTE, **changes):
    return {
        "is_error": False, "subtype": "success", "modelUsage": {"claude-opus-5-6": {}},
        "structured_output": {"plain_summary": "תקציר", "tags": [
            {"axis": "welfare", "direction": -1, "explanation": "הסבר", "quote": quote}] if quote else [],
            "domains": ["social"]} | changes,
    }


def error(message, status=None):
    return {"is_error": True, "subtype": "success", "result": message, "api_error_status": status}


WRONG = "ציטוט שלא קיים"
LIMIT = error("You've hit your session limit · resets 3:45pm", 429)


class FakeClaude:
    def __init__(self, folder):
        self.folder = folder
        path = folder / "claude"
        path.write_text(FAKE.format(python=sys.executable))
        path.chmod(0o755)
        self.auth(loggedIn=True, authMethod="claude.ai")
        self.replies(answer())

    def auth(self, **status):
        (self.folder / "auth.json").write_text(json.dumps(status))

    def replies(self, *replies):
        (self.folder / "replies.json").write_text(json.dumps(replies))

    @property
    def calls(self):
        log = self.folder / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    @property
    def prompts(self):
        return [c["prompt"] for c in self.calls if "-p" in c["argv"]]


@pytest.fixture
def claude(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return FakeClaude(tmp_path)


@pytest.fixture
async def laws(db, monkeypatch):
    """Three laws; the in-memory database must outlive the script."""
    await write_laws(db, [
        BILL | {"Id": n, "Name": f"חוק {n}", "PublicationDate": f"2026-01-0{n}T00:00:00+02:00"} for n in (1, 2, 3)])
    await db.commit()

    async def keep_open():
        pass

    monkeypatch.setattr(get_db_handler(), "dispose", keep_open)
    return {d.title: d.id for d in await db.scalars(select(Decision))}


async def analysed(db):
    rows = await db.scalars(select(Decision.title).where(Decision.analyzed_at.is_not(None)))
    return set(rows)


@pytest.mark.parametrize("status", [
    {"loggedIn": True, "authMethod": "api_key"},
    {"loggedIn": False, "authMethod": "none"},
    {},
])
async def test_refuses_without_claude_ai_login(claude, laws, db, capsys, status):
    claude.auth(**status)
    assert await tag_script.main(limit=5) == 1
    assert "not signed in with a claude.ai account" in capsys.readouterr().out
    assert claude.prompts == []
    assert await analysed(db) == set()


async def test_child_is_isolated(claude, laws, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                 "CLAUDE_API_KEY", "CLAUDE_CODE_USE_BEDROCK"):
        monkeypatch.setenv(name, "must-not-leak")
    assert await tag_script.main(limit=1) == 0

    login, run = claude.calls
    for call in (login, run):
        assert "must-not-leak" not in call["env"].values()
        assert call["files"] == []
        # The login is checked under the same settings the analysis uses.
        assert call["argv"][:3] == ["--setting-sources", "project,local", "--safe-mode"]
    argv = run["argv"]
    assert argv[argv.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in argv
    # Law text goes through stdin, never the command line.
    assert QUOTE in run["prompt"] and not any(QUOTE in arg for arg in argv)


async def tagged(db, title="חוק 3") -> Decision:
    db.expire_all()
    return await db.scalar(select(Decision).where(Decision.title == title).options(selectinload(Decision.domain_rows), selectinload(Decision.subject_rows)))


async def test_a_wrong_quote_is_corrected(claude, laws, db, capsys):
    claude.replies(answer(WRONG), answer())
    assert await tag_script.main(limit=1) == 0
    law = await tagged(db)
    assert [t.quote for t in law.tags] == [QUOTE] and law.domains == ["social"] and not law.analysis_partial
    first, second = claude.prompts
    # The same law again, with the answer, what is wrong, and that leaving it out is as good.
    assert second.startswith(first) and WRONG in second and "the quote for welfare" in second
    assert "leave the tag out. Both are equally good" in second
    assert "1 needed a correction, 0 tags were dropped" in capsys.readouterr().out
    # The same isolation.
    runs = [c["argv"] for c in claude.calls if "-p" in c["argv"]]
    assert runs[0] == runs[1] and not any(WRONG in arg for arg in runs[1])


async def test_a_wrong_tag_can_be_left_out(claude, laws, db, capsys):
    claude.replies(answer(WRONG), answer(None))
    assert await tag_script.main(limit=1) == 0
    law = await tagged(db)
    assert law.tags == [] and law.analysis_partial
    assert "1 needed a correction, 1 tags were dropped" in capsys.readouterr().out


@pytest.mark.parametrize("change", [
    {"domains": ["sport"]}, {"domains": ["social", "social"]}, {"plain_summary": ""},
    {"tags": [{"axis": "left", "direction": 1, "explanation": "", "quote": QUOTE}]},
    {"tags": [{"axis": "welfare", "direction": 0, "explanation": "", "quote": QUOTE}]},
])
async def test_other_mistakes_are_corrected_too(claude, laws, db, change):
    claude.replies(answer(**change), answer())
    assert await tag_script.main(limit=1) == 0
    assert (await tagged(db)).domains == ["social"] and len(claude.prompts) == 2


async def test_an_accepted_answer_belongs_to_the_law_we_asked_about(claude, laws, db):
    claude.replies(answer(id=laws["חוק 1"], external_id="1", title="חוק 1"))
    assert await tag_script.main(limit=1) == 0
    assert await analysed(db) == {"חוק 3"}


async def test_a_limit_in_the_middle_of_a_correction(claude, laws, db):
    claude.replies(answer(WRONG), LIMIT)
    assert await tag_script.main(limit=5) == 1
    assert await analysed(db) == set() and len(claude.prompts) == 2


async def test_chosen_bills(claude, laws, db):
    assert await tag_script.main(bills=[2]) == 0
    assert await analysed(db) == {"חוק 2"}
    with pytest.raises(SystemExit, match="999"):
        await tag_script.main(bills=[1, 999])
    assert len(claude.prompts) == 1


async def test_usage_limit_stops_and_rerun_resumes(claude, laws, db, capsys):
    claude.replies(answer(), LIMIT)
    assert await tag_script.main(limit=5) == 1
    out = capsys.readouterr().out
    assert "Stopped: You've hit your session limit" in out and "1 analysed, 0 failed" in out
    assert await analysed(db) == {"חוק 3"}
    assert len(claude.prompts) == 2  # did not try the third law

    claude.replies(answer())
    assert await tag_script.main(limit=5) == 0
    assert await analysed(db) == {"חוק 1", "חוק 2", "חוק 3"}
    assert len(claude.prompts) == 4  # the finished law was not paid for again


@pytest.mark.parametrize("bad, tries", [
    (answer(WRONG), 3),
    (answer() | {"structured_output": {"tags": []}}, 3),
    # Nothing to correct.
    (error("API Error: 500 Internal server error", 500), 1),
    ({"is_error": False, "stop_reason": "refusal"}, 1),
])
async def test_one_bad_law_does_not_stop_the_run(claude, laws, db, capsys, bad, tries):
    claude.replies(*[bad] * tries, answer())
    assert await tag_script.main(limit=5) == 1
    assert len(claude.prompts) == tries + 2
    assert "2 analysed, 1 failed" in capsys.readouterr().out
    assert await analysed(db) == {"חוק 1", "חוק 2"}


@pytest.mark.parametrize("fatal", ["error: unknown option", error("Invalid credentials", 401)])
async def test_failures_that_would_repeat_stop_the_run(claude, laws, fatal):
    claude.replies(fatal)
    assert await tag_script.main(limit=5) == 1
    assert len(claude.prompts) == 1


async def test_timeout_fails_only_that_law(claude, laws, db, monkeypatch):
    monkeypatch.setattr(claude_cli, "TIMEOUT_SECONDS", 4)
    claude.replies("hang", answer())
    assert await tag_script.main(limit=2) == 1
    assert await analysed(db) == {"חוק 2"}


async def test_the_prompt_asks_to_keep_the_official_terms(claude, laws):
    assert await tag_script.main(limit=1) == 0
    argv = claude.calls[-1]["argv"]
    assert (
        "No praise, criticism or speculation about motives. Keep the official summary's own terms for taxes, "
        "payments, rights and public bodies; do not replace them with a similar word."
    ) in argv[argv.index("--system-prompt") + 1]


async def test_the_prompt_gives_no_date_of_today(claude, laws):
    """So the same law always gets the same question, and the text stays true as time passes."""
    assert await tag_script.main(limit=1) == 0
    argv = claude.calls[-1]["argv"]
    system = argv[argv.index("--system-prompt") + 1]
    assert "You don't know today's date" in system and not re.search(r"20\d\d", system)


async def test_a_law_about_a_tax_alone_is_never_a_strong_change(claude, laws):
    assert await tag_script.main(limit=1) == 0
    argv = claude.calls[-1]["argv"]
    system = argv[argv.index("--system-prompt") + 1]
    assert "the direction is -1, and when it only lowers it or exempts from it the direction is 1, never stronger" in system
    # The two ends mirror each other.
    assert "-2 = יותר שירותים וקצבאות, גם במחיר של יותר מיסים; +2 = פחות מיסים, גם במחיר של פחות שירותים וקצבאות" in system


async def test_the_rules_for_tags_follow_the_explanation_line(claude, laws):
    assert await tag_script.main(limit=1) == 0
    argv = claude.calls[-1]["argv"]
    system = argv[argv.index("--system-prompt") + 1]
    tags = system[system.index("\ntags:"):system.index("\n\nJudge the law's effect")]
    assert re.findall(r"^- ([^:]+):", tags, re.M) == [
        "direction", "quote", "explanation", "main change", "both ways", "extension", "ending",
        "security_liberties, powers", "security_liberties, punishment", "welfare, payments", "commemoration"]
    # The answer has a direction from -2 to 2, and no field called strength.
    for rule in ("extension", "ending"):
        [line] = re.findall(rf"^- {rule}: .*", tags, re.M)
        assert "The direction is always 1 or -1, never stronger." in line
    assert "strength" not in system


async def test_a_law_analysed_at_version_4_stays_shown_until_it_is_analysed_again(claude, client, laws, db):
    assert await tag_script.main(limit=5) == 0
    assert ANALYSIS_VERSION == 5
    await db.execute(update(Decision).where(Decision.title == "חוק 2").values(analysis_version=4))
    await db.commit()
    db.expire_all()
    [listed] = [law for law in (await client.get("/api/laws")).json() if law["title"] == "חוק 2"]
    assert listed["tags"] and listed["analyzed_at"]
    law = (await client.get(f"/api/laws/{listed['id']}")).json()
    assert law["tags"] and law["plain_summary"] == "תקציר"

    assert await tag_script.main(limit=5) == 0
    assert len(claude.prompts) == 4 and "<title>חוק 2</title>" in claude.prompts[-1]
    assert set(await db.scalars(select(Decision.analysis_version))) == {5}


async def test_chosen_ids(claude, laws, db, capsys):
    assert await tag_script.main(ids=[laws["חוק 1"]]) == 0
    assert await analysed(db) == {"חוק 1"}

    assert await tag_script.main(ids=[laws["חוק 1"], laws["חוק 2"]]) == 0
    assert f"Skipping, already analysed, without a summary, or from before the 25th Knesset: [{laws['חוק 1']}]" in capsys.readouterr().out
    assert len(claude.prompts) == 2

    with pytest.raises(SystemExit, match="999"):
        await tag_script.main(ids=[999])
