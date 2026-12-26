from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from .configuration import settings
from .db import get_db
from .models import User

ALGORITHM = "HS256"
# How new a sign-in must be to delete the account.
RECENT = timedelta(minutes=10)


def create_session_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "version": user.session_version,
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


async def _session(request: Request, db: AsyncSession) -> tuple[User, datetime]:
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
        user_id, version, signed_in = int(payload["sub"]), payload["version"], payload["iat"]
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")

    user = await db.get(User, user_id)
    if user is None or user.session_version != version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    return user, datetime.fromtimestamp(signed_in, timezone.utc)


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    return (await _session(request, db))[0]


async def get_recent_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    """For what can't be undone: an old session, perhaps left open on a shared computer, isn't enough."""
    user, signed_in = await _session(request, db)
    if datetime.now(timezone.utc) - signed_in > RECENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sign in again")
    return user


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
