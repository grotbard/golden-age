"""Serves the built site from this process, so that it and the API share one origin."""

import hashlib
import mimetypes
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response

# The browser may keep it, but asks each time whether it is still the same.
ASK = "no-cache"
# The names of these files change with their content.
KEEP = "public, max-age=31536000, immutable"


def _unchanged(request: Request, tag: str, modified: datetime) -> bool:
    if known := request.headers.get("if-none-match"):
        # Then the date doesn't count: after a return to an older build it would say "unchanged".
        return "*" == known.strip() or tag in [one.strip().removeprefix("W/") for one in known.split(",")]
    try:
        since = parsedate_to_datetime(request.headers.get("if-modified-since", ""))
        return modified <= (since if since.tzinfo else since.replace(tzinfo=timezone.utc))
    except (TypeError, ValueError):
        return False


def _checked(request: Request, file: Path) -> Response:
    """The file, or a 304 if the browser already has it."""
    body = file.read_bytes()
    # By content: two builds can have files of the same size and time.
    tag = f'"{hashlib.sha256(body).hexdigest()[:24]}"'
    modified = datetime.fromtimestamp(int(file.stat().st_mtime), timezone.utc)
    headers = {"Cache-Control": ASK, "ETag": tag, "Last-Modified": format_datetime(modified, usegmt=True)}
    if _unchanged(request, tag, modified):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=mimetypes.guess_type(file.name)[0] or "application/octet-stream", headers=headers)


def add_site(app: FastAPI, build: Path) -> None:
    """Every address that isn't the API's. Call it last, since it takes whatever is left."""
    root = build.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str, request: Request) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        try:
            file = (root / path).resolve()
            # Only files genuinely inside the build.
            found = file.is_file() and file.is_relative_to(root)
        except (OSError, ValueError):
            # A name too long for the file system, or one that no file can have.
            found = False
        if path == "assets" or path.startswith("assets/"):
            # Never the page instead: a browser would keep it as if it were the script.
            if not found or not file.is_relative_to(root / "assets"):
                raise HTTPException(404, "Not found", headers={"Cache-Control": "no-store"})
            return FileResponse(file, headers={"Cache-Control": KEEP})
        return _checked(request, file if found else root / "index.html")
