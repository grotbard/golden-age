"""Runs Claude through the logged-in Claude Code CLI, on the operator's machine.

Never uses an API key: the child process gets an environment without any
Claude or Anthropic variables, and we refuse to start unless the CLI itself
says it is signed in with a claude.ai account.

Prompts contain text from outside, so the model gets no tools, no MCP servers
and an empty working directory.
"""

import asyncio
import json
import os
import re
import tempfile

# No "user" source: global settings may inject an API key into the CLI.
ISOLATION_FLAGS = ["--setting-sources", "project,local", "--safe-mode"]
TIMEOUT_SECONDS = 300

_LIMIT_MESSAGE = re.compile(r"hit your .*limit|limit reached|out of .*usage|usage credits", re.I)


class ClaudeError(RuntimeError):
    """This one request failed; the next may work."""


class ClaudeUnavailable(RuntimeError):
    """Every further request would fail too, so the run must stop."""


class UsageLimitReached(ClaudeUnavailable):
    pass


def child_env() -> dict[str, str]:
    """Our environment minus everything that could redirect or bill the CLI."""
    return {
        name: value
        for name, value in os.environ.items()
        if name == "CLAUDE_CONFIG_DIR" or not name.startswith(("ANTHROPIC_", "CLAUDE"))
    }


async def _run(args: list[str], stdin: str = "") -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="golden-age-") as empty:
        try:
            process = await asyncio.create_subprocess_exec(
                "claude", *ISOLATION_FLAGS, *args,
                cwd=empty,
                env=child_env(),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise ClaudeUnavailable("the `claude` command is not installed") from exc
        try:
            out, err = await asyncio.wait_for(
                process.communicate(stdin.encode()), TIMEOUT_SECONDS
            )
        except TimeoutError as exc:
            raise ClaudeError(f"no answer within {TIMEOUT_SECONDS} seconds") from exc
        finally:
            # Also reached on Ctrl+C: never leave a run going in the background.
            if process.returncode is None:
                process.kill()
                await process.wait()
        return process.returncode, out.decode(), err.decode()


async def require_claude_login() -> None:
    _, out, _ = await _run(["auth", "status", "--json"])
    try:
        status = json.loads(out)
    except ValueError:
        status = {}
    if status.get("loggedIn") is not True or status.get("authMethod") != "claude.ai":
        # The method only: the full status holds account details.
        raise ClaudeUnavailable(
            f"not signed in with a claude.ai account (auth method: {status.get('authMethod')}). "
            "Run `claude auth login` and try again"
        )


async def ask(prompt: str, *, system: str, schema: dict, model: str) -> tuple[dict, str]:
    """Returns the structured answer and the model that produced it."""
    code, out, err = await _run(
        [
            "-p",
            "--output-format", "json",
            "--json-schema", json.dumps(schema),
            "--system-prompt", system,
            "--model", model,
            "--effort", "medium",
            "--tools", "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
        ],
        stdin=prompt,
    )
    try:
        reply = json.loads(out)
    except ValueError as exc:
        # No JSON result means the CLI did not run at all, e.g. a rejected flag.
        raise ClaudeUnavailable(f"exit code {code}: {(err or out).strip()[:500]}") from exc

    if reply.get("is_error"):
        message = str(reply.get("result") or reply.get("errors") or reply.get("subtype"))[:500]
        status = reply.get("api_error_status")
        if _LIMIT_MESSAGE.search(message):
            raise UsageLimitReached(message)
        if status in (400, 401, 403, 404, 429):
            raise ClaudeUnavailable(f"{status}: {message}")
        raise ClaudeError(message)
    answer = reply.get("structured_output")
    if not isinstance(answer, dict):
        raise ClaudeError(f"no structured output (stop reason: {reply.get('stop_reason')})")

    used = reply.get("modelUsage") or {}
    if model in used or not used:
        return answer, model
    return answer, max(used, key=lambda name: used[name].get("outputTokens", 0))
