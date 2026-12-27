import logging
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .db import get_db
from .home import accounts_open
from .models import Citizen

log = logging.getLogger(__name__)

ALGORITHM = "HS256"
# How new a sign-in must be to delete the account.
RECENT = timedelta(minutes=10)

ADMIN_KEY = "X-Admin-Key"
SHORTEST_KEY = 32
# After this many wrong keys in a minute, from anyone, the next ones get 429.
WRONG_KEYS = 10
WRONG_KEYS_SECONDS = 60
_wrong_keys: deque[float] = deque(maxlen=WRONG_KEYS)


def refusal(status_code: int, code: str, message: str, **more) -> HTTPException:
    """The one form of every error of the routes that need the key."""
    return HTTPException(status_code, {"code": code, "message": message, **more})


def check_admin_key(request: Request) -> None:
    """Never looks at the visitor's session, and never says or logs what was sent."""
    key = settings.security.admin_key.get_secret_value().strip()
    if len(key) < SHORTEST_KEY:
        raise refusal(503, "writes_off", f"The server has no admin key of at least {SHORTEST_KEY} characters, so this is off.")
    sent = request.headers.get(ADMIN_KEY)
    # The right key always works: strangers who send wrong ones must not lock the owner out.
    if sent and secrets.compare_digest(sent.encode(), key.encode()):
        return
    now = time.monotonic()
    if len(_wrong_keys) == WRONG_KEYS and now - _wrong_keys[0] < WRONG_KEYS_SECONDS:
        error = refusal(429, "too_many_attempts", "Too many wrong keys. Wait a minute, or send the right one.")
        error.headers = {"Retry-After": str(WRONG_KEYS_SECONDS)}
        raise error
    if sent:
        _wrong_keys.append(now)
        log.warning("A wrong admin key was sent")
    raise refusal(401, "wrong_key", f"The header {ADMIN_KEY} is missing or wrong.")


def create_session_token(citizen: Citizen) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(citizen.id),
        "version": citizen.session_version,
        # The time of the sign-in: a session is never renewed without one.
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.security.session_ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.security.secret_key.get_secret_value(), algorithm=ALGORITHM)


def decode_session_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.security.secret_key.get_secret_value(), algorithms=[ALGORITHM])


def set_session_cookie(response, token: str) -> None:
    response.set_cookie(
        key=settings.security.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.security.session_ttl_hours * 3600,
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(settings.security.session_cookie_name, path="/")


async def _session(request: Request, db: AsyncSession) -> tuple[Citizen, datetime]:
    """Who is signed in, and since when."""
    token = request.cookies.get(settings.security.session_cookie_name)
    if not token:
        # Allow Bearer tokens too, which keeps the API usable from scripts/tests.
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    try:
        payload = decode_session_token(token)
        citizen_id, version, signed_in = int(payload["sub"]), payload["version"], payload["iat"]
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")

    if not await accounts_open(db):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": "accounts_closed"})
    citizen = await db.get(Citizen, citizen_id)
    if citizen is None or citizen.session_version != version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    return citizen, datetime.fromtimestamp(signed_in, timezone.utc)


async def get_current_citizen(request: Request, db: AsyncSession = Depends(get_db)) -> Citizen:
    return (await _session(request, db))[0]


async def get_recent_citizen(request: Request, db: AsyncSession = Depends(get_db)) -> Citizen:
    """For what can't be undone: an old session, perhaps left open on a shared computer, isn't enough."""
    citizen, signed_in = await _session(request, db)
    if datetime.now(timezone.utc) - signed_in > RECENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sign in again")
    return citizen


def from_our_site(request: Request) -> bool:
    """Browsers name the site behind every request that can change something.
    One without a name isn't from our pages."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    ours = {_origin(settings.frontend_url), _origin(settings.public_api_url)}
    return request.headers.get("Origin") in ours


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()
