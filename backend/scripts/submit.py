"""Have Claude choose what a new law is about, and add the law through the API.

    python -m scripts.submit law.json

The file holds the fields of POST /api/laws without the tags: external_id, title, term, source_url
and official_summary, and if known published_at and committee. Nothing is sent when the summary
doesn't settle the tags. Never writes to the database itself.

The API's address and key come only from GOLDEN_PUBLIC_API_URL and GOLDEN_SECURITY__ADMIN_KEY,
and neither is ever printed.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.claude_cli import ClaudeError, ClaudeUnavailable, require_claude_login
from app.configuration import settings
from app.security import ADMIN_KEY
from app.tagging import TaggingError, Unclear, choose_domains


def read_law(path: Path) -> dict:
    try:
        law = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Can't read {path}: {exc}") from None
    if not isinstance(law, dict) or not isinstance(law.get("title"), str) or not law["title"].strip():
        raise SystemExit("The file must hold one law, with a title.")
    if not isinstance(law.get("official_summary"), str | None):
        raise SystemExit("official_summary must be text.")
    if chosen := law.keys() & {"domains", "domains_by"}:
        raise SystemExit(f"Claude chooses the tags, so leave out: {', '.join(sorted(chosen))}")
    return law


def check_address(api: str) -> str:
    """The key goes there, so never unencrypted to another machine."""
    parts = urlsplit(api)
    local = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")
    if not parts.hostname or not (local or parts.scheme == "https"):
        raise SystemExit("GOLDEN_PUBLIC_API_URL must be an https address, or http on this machine.")
    return api.rstrip("/")


def outcome(response: httpx.Response, sent: dict) -> tuple[bool, str]:
    """Whether the API confirmed that it saved this law, and what to tell."""
    try:
        body = response.json()
    except ValueError:
        body = None
    body = body if isinstance(body, dict) else {}
    if response.status_code == 201:
        if body.get("external_id") == sent["external_id"] and set(body.get("domains") or []) == set(sent["domains"]):
            shown = "" if body.get("confirmed") else "; hidden on the site until the Knesset's feed has it"
            return True, f"inserted, id {body.get('id')}{shown}"
        return False, "unclear: the API answered 201, but not with this law and these tags"
    detail = body.get("detail")
    if not isinstance(detail, dict):
        return False, f"failed: status {response.status_code}, not in the form of our API"
    if detail.get("code") == "law_exists":
        return False, f"duplicate: already stored as id {detail.get('id')}. Nothing was changed"
    problems = "".join(f"\n  - {p.get('field')}: {p.get('message')}" for p in detail.get("problems", []))
    return False, f"refused: {response.status_code} {detail.get('code')}: {detail.get('message')}{problems}"


async def main(law: dict, client: httpx.AsyncClient | None = None) -> int:
    api = check_address(settings.public_api_url)
    key = settings.security.admin_key.get_secret_value().strip()
    if not key:
        raise SystemExit("GOLDEN_SECURITY__ADMIN_KEY isn't set, so nothing can be sent.")
    print(f"Law: {law.get('external_id')} · {law['title']}")
    try:
        await require_claude_login()
        choice, model = await choose_domains(law["title"], law.get("official_summary"))
    except Unclear as exc:
        print(f"Tags: none, not certain\nNeeded: {exc}\nAPI: nothing was sent")
        return 1
    except (TaggingError, ClaudeError, ClaudeUnavailable) as exc:
        print(f"Tags: none, {type(exc).__name__}: {exc}\nAPI: nothing was sent")
        return 1
    print(f"Tags: {', '.join(d.value for d in choice.domains)} (by {model})\nWhy: {choice.explanation}", flush=True)

    sent = {"external_id": None} | law | {"domains": [d.value for d in choice.domains], "domains_by": "ai"}
    try:
        async with client or httpx.AsyncClient(timeout=30) as http:
            response = await http.post(f"{api}/api/laws", json=sent, headers={ADMIN_KEY: key})
    except httpx.ConnectError:
        print("API: failed, no connection. Nothing was saved")
        return 1
    except httpx.HTTPError as exc:
        print(f"API: unknown, {type(exc).__name__}. It may have been saved: run this again, and a duplicate means it was")
        return 1
    saved, message = outcome(response, sent)
    print(f"API: {message}")
    return 0 if saved else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("law", type=Path, help="JSON file with the law")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(read_law(args.law))))
