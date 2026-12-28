import logging
import secrets
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ..configuration import settings
from ..db import get_db
from ..consent import JOINING, account_notice, consent_version, joining_allowed, storing_allowed
from ..forgetting import delete_citizen
from ..home import accounts_open
from ..models import Citizen, CitizenAnswers, CitizenConsent, CitizenHome, ConsentKind
from ..schemas import CitizenOut, ConsentOut, EverythingOut
from ..security import (
    clear_session_cookie,
    create_session_token,
    get_current_citizen,
    get_recent_citizen,
    set_session_cookie,
)
from .profile import shown

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"

OAUTH_STATE_COOKIE = "golden_oauth_state"


class SignInFailed(Exception):
    """Google sign-in could not be completed."""


def _back_to_site(outcome: str) -> RedirectResponse:
    """The visitor came by a link, so every outcome is a page, never raw JSON.
    The site turns `outcome` (ok, cancelled, failed, read_first) into a message."""
    response = RedirectResponse(f"{settings.frontend_url}/login?login={outcome}")
    response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
    return response


def _google_open() -> bool:
    return settings.google.configured and joining_allowed()


@router.get("/config")
async def auth_config(db: AsyncSession = Depends(get_db)) -> dict:
    """What the page may offer: ways to join or sign in, and keeping the answers."""
    here = await accounts_open(db)
    if not here:
        log.error("The accounts are closed: this looks like a restored backup. Run scripts/after_restore.py")
    google = here and _google_open()
    return {"google_enabled": google, "methods": ["google"] if google else [], "storing": here and storing_allowed(),
            "notice": account_notice() if google else [], "joining": JOINING if google else None,
            "joining_version": consent_version() if google else None,
            # Also for whoever has no account, and while joining is closed.
            "contact": settings.operator.contact.strip() or None,
            # Every account was removed then, and people have to join again.
            "emptied_at": await db.scalar(select(CitizenHome.emptied_at))}


@router.get("/google/login")
async def google_login(agreed: str | None = None) -> RedirectResponse:
    """`agreed` is the version of the text beside the button. Without it nobody can join, only sign in."""
    if not _google_open():
        log.error("Google sign-in requested, but it or the operator's details are not configured")
        return _back_to_site("failed")
    # A page that was open since before the text changed.
    if agreed is not None and agreed != consent_version():
        return _back_to_site("read_first")
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": settings.google.client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    response = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")
    # CSRF guard: the state we get back must match this cookie.
    response.set_cookie(
        OAUTH_STATE_COOKIE,
        # What they agreed to waits here until they are back. Neither part has a dot.
        f"{state}.{agreed or ''}",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return response


async def _record_joining(db: AsyncSession, citizen: Citizen, version: str) -> None:
    """Once for each text. The caller commits, together with the account."""
    last = await db.scalar(select(CitizenConsent.version).where(
        CitizenConsent.citizen_id == citizen.id, CitizenConsent.kind == ConsentKind.joining).order_by(CitizenConsent.id.desc()).limit(1))
    if last != version:
        db.add(CitizenConsent(citizen_id=citizen.id, kind=ConsentKind.joining, version=version, given_at=datetime.now(timezone.utc)))


async def _verify_google_id_token(id_token: str) -> dict:
    """Validate the ID token signature and claims against Google's JWKS."""
    async with httpx.AsyncClient(timeout=10) as client:
        jwks = (await client.get(GOOGLE_JWKS_URL)).json()

    try:
        header = jwt.get_unverified_header(id_token)
        key = next(k for k in jwks["keys"] if k["kid"] == header["kid"])
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key)
        return jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=settings.google.client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
        )
    except (StopIteration, KeyError, jwt.PyJWTError) as exc:
        raise SignInFailed(f"invalid identity token: {exc}") from exc


async def _google_claims(expected_state: str, code: str | None, state: str | None) -> dict:
    """Exchange the callback's code for the verified identity behind it."""
    if not expected_state or not state or not secrets.compare_digest(state, expected_state):
        raise SignInFailed("state mismatch")
    if not code:
        raise SignInFailed("no authorization code")

    async with httpx.AsyncClient(timeout=10) as client:
        token_res = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google.client_id,
                "client_secret": settings.google.client_secret.get_secret_value(),
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if token_res.status_code != 200:
        raise SignInFailed(f"token exchange returned {token_res.status_code}")
    id_token = token_res.json().get("id_token")
    if not id_token:
        raise SignInFailed("no id_token in the response")

    claims = await _verify_google_id_token(id_token)
    if not claims.get("email_verified", False):
        raise SignInFailed("email is not verified")
    return claims


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    if not joining_allowed():
        return _back_to_site("failed")
    if error:
        return _back_to_site("cancelled" if error == "access_denied" else "failed")
    expected_state, _, agreed = request.cookies.get(OAUTH_STATE_COOKIE, "").partition(".")
    try:
        claims = await _google_claims(expected_state, code, state)
    except (SignInFailed, httpx.HTTPError, ValueError) as exc:
        log.warning("Google sign-in failed: %s", exc)
        return _back_to_site("failed")

    try:
        if not await accounts_open(db):
            log.error("Nobody can sign in: this looks like a restored backup. Run scripts/after_restore.py")
            return _back_to_site("failed")
        # Only ever by Google's own id, never by email.
        citizen = await db.scalar(select(Citizen).where(Citizen.google_sub == claims["sub"]))
        if citizen is None:
            # No account without the text. It may also have changed while they were at Google.
            if agreed != consent_version():
                return _back_to_site("read_first")
            citizen = Citizen(google_sub=claims["sub"])
            db.add(citizen)
        citizen.email = claims["email"].strip().lower()
        # Google sends a picture with the name. We don't show it, so we don't keep it.
        citizen.full_name = claims.get("name", "")
        if agreed == consent_version():
            await db.flush()
            await _record_joining(db, citizen, agreed)
        await db.commit()
    except SQLAlchemyError as exc:
        # Its text can hold the email.
        log.error("Could not save the account after a Google sign-in: %s", type(exc).__name__)
        return _back_to_site("failed")

    # Google shares identity only, never political views. The frontend loads
    # the saved profile next and offers the questionnaire if there is none.
    response = _back_to_site("ok")
    set_session_cookie(response, create_session_token(citizen))
    return response


@router.get("/me", response_model=CitizenOut)
async def me(citizen: Citizen = Depends(get_current_citizen)):
    return citizen


@router.get("/me/everything", response_model=EverythingOut)
async def everything(citizen: Citizen = Depends(get_current_citizen), db: AsyncSession = Depends(get_db)):
    """All that is kept about whoever asks."""
    row = await db.get(CitizenAnswers, citizen.id)
    consents = await db.scalars(select(CitizenConsent).where(CitizenConsent.citizen_id == citizen.id).order_by(CitizenConsent.id))
    return EverythingOut(
        email=citizen.email, full_name=citizen.full_name, phone=citizen.phone, joined_at=citizen.created_at,
        signs_in_with_google=citizen.google_sub is not None, answers=row and await shown(db, row),
        consents=[ConsentOut.model_validate(one) for one in consents],
    )


@router.post("/logout", status_code=204)
async def logout() -> Response:
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@router.post("/logout-everywhere", status_code=204)
async def logout_everywhere(citizen: Citizen = Depends(get_current_citizen), db: AsyncSession = Depends(get_db)) -> Response:
    """Ends every session of this account, on every device."""
    await db.execute(update(Citizen).where(Citizen.id == citizen.id).values(session_version=Citizen.session_version + 1))
    await db.commit()
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@router.delete("/me", status_code=204)
async def delete_account(citizen: Citizen = Depends(get_recent_citizen), db: AsyncSession = Depends(get_db)) -> Response:
    """Removes the account and all that is kept with it. Needs a recent sign-in."""
    await delete_citizen(db, citizen)
    await db.commit()
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response
