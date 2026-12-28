"""Keeping a citizen's answers: only when the server may, only after consent, and only encrypted."""
import asyncio
import base64
import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text

from app import main
from app.configuration import settings
from app.models import CitizenAnswers, CitizenConsent, CitizenDeletion
from app.sealing import Unreadable, seal, unseal

from .test_accounts import OTHER_VIEWS as OTHER, VIEWS, google, said, sign_in  # noqa: F401


def key() -> SecretStr:
    return SecretStr(base64.b64encode(secrets.token_bytes(32)).decode())


async def test_the_database_never_holds_the_answers_in_the_clear(client, auth, storing, db):
    saved = (await client.put("/api/profile", headers=auth, json=said())).json()
    assert saved["positions"] == VIEWS and saved["ask_again"] is False
    read = (await client.get("/api/profile", headers=auth)).json()
    assert (read["positions"], read["revision"]) == (VIEWS, saved["revision"])
    row = str((await db.execute(text("SELECT * FROM citizen_answers"))).one())
    assert "economy" not in row and "position" not in row
    again = await client.put("/api/profile", headers=auth, json=said(revision=saved["revision"]))
    assert str((await db.execute(text("SELECT sealed FROM citizen_answers"))).one()) not in row and again.status_code == 200


def test_sealed_answers_open_only_for_whom_and_as_they_were(storing, monkeypatch):
    sealed = seal(1, VIEWS)
    assert unseal(1, sealed) == VIEWS and seal(1, VIEWS) != sealed
    broken = sealed[:-6] + ("A" if sealed[-6] != "A" else "B") + sealed[-5:]
    for whose, what in ((2, sealed), (1, broken), (1, ""), (1, "x"), (1, sealed.split(".")[0] + "."), (1, json.dumps(VIEWS))):
        with pytest.raises(Unreadable):
            unseal(whose, what)
    # A new key reads what the last one wrote, and writes its own.
    old = settings.security.answers_key
    monkeypatch.setattr(settings.security, "answers_key", key())
    with pytest.raises(Unreadable):
        unseal(1, sealed)
    monkeypatch.setattr(settings.security, "answers_old_key", old)
    assert unseal(1, sealed) == VIEWS and seal(1, VIEWS).split(".")[0] != sealed.split(".")[0]


@pytest.mark.parametrize("group, name, value", [
    ("security", "answers_key", SecretStr("")), ("security", "answers_key", SecretStr("too short")),
    ("security", "answers_key", SecretStr(base64.b64encode(b"x" * 31).decode())),
    ("operator", "name", ""), ("operator", "contact", " "), ("operator", "host", ""), ("operator", "host_country", ""), ("operator", "host_company", ""),
])
async def test_keeps_nothing_when_anything_is_missing(client, auth, storing, db, monkeypatch, group, name, value):
    body = said()
    assert (await client.get("/api/auth/config")).json()["storing"] is True
    # Between the page that offered it and the save.
    monkeypatch.setattr(getattr(settings, group), name, value)
    assert (await client.get("/api/auth/config")).json()["storing"] is False
    assert (await client.get("/api/profile/consent")).status_code == 503
    refused = await client.put("/api/profile", headers=auth, json=body)
    assert (refused.status_code, refused.json()["detail"]) == (503, {"code": "storing_off"})
    assert await db.scalar(select(CitizenAnswers)) is None and await db.scalar(select(CitizenConsent)) is None


async def test_joining_is_open_only_when_the_operator_is_named(client, google, monkeypatch):  # noqa: F811
    config = (await client.get("/api/auth/config")).json()
    assert config["google_enabled"] is True and config["methods"] == ["google"] and "מפעיל לדוגמה" in str(config["notice"])
    # All that an account keeps, who has it and where, and what stays after deleting it.
    for said_of in ("השם", "האימייל", "המספר הפנימי שלך ב־Google", "מועד ההצטרפות", "חברה לדוגמה, חברה דמיונית", "ארץ לדוגמה", "עד 7 ימים", "8 ימים", "סעיף 13", "קישור לתמונה", "רק מגיל 18", "לשנות אותם שם", "ולאיזה נוסח"):
        assert said_of in " ".join(config["notice"])
    monkeypatch.setattr(settings.operator, "host_country", " ")
    closed = (await client.get("/api/auth/config")).json()
    # Whoever has no account can still write to us.
    assert (closed["google_enabled"], closed["contact"]) == (False, "contact@example.com")
    monkeypatch.setattr(settings.operator, "contact", "")
    assert (await client.get("/api/auth/config")).json() == {"google_enabled": False, "methods": [], "storing": False, "notice": [], "joining": None, "joining_version": None, "contact": None, "emptied_at": None}
    assert (await client.get("/api/auth/google/login")).headers["location"].endswith("/login?login=failed")
    assert (await client.get("/api/auth/google/callback?code=c&state=s")).headers["location"].endswith("/login?login=failed")


async def test_consent(client, auth, storing, db, monkeypatch):
    shown = (await client.get("/api/profile/consent")).json()
    assert shown["statement"] == "אני בן או בת 18 ומעלה, ומסכים או מסכימה לשמירת תשובותיי ולאחסונן מחוץ לישראל כמפורט כאן."
    for said_of in ("מפעיל לדוגמה", "contact@example.com", "חברה לדוגמה", "חברה דמיונית", "ארץ לדוגמה", "עד 7 ימים", "8 ימים", "סעיף 14", "לאיזה נוסח"):
        assert said_of in " ".join(shown["notice"])

    for body, code in ((said(consent=False), 400), (said(consent_version="1-other"), 409)):
        assert (await client.put("/api/profile", headers=auth, json=body)).status_code == code
    assert await db.scalar(select(CitizenConsent)) is None
    saved = (await client.put("/api/profile", headers=auth, json=said())).json()
    saved = (await client.put("/api/profile", headers=auth, json=said(OTHER, saved["revision"]))).json()
    given = (await db.scalars(select(CitizenConsent))).all()
    assert [(c.kind.value, c.version, c.withdrawn_at) for c in given] == [("answers", shown["version"], None)]

    # Another host: they are asked again, and the old yes doesn't count for a save.
    old = said(VIEWS, saved["revision"])
    monkeypatch.setattr(settings.operator, "host_company", "אחרת")
    assert (await client.get("/api/profile", headers=auth)).json()["ask_again"] is True
    monkeypatch.setattr(settings.operator, "host_company", "דמיונית")
    assert (await client.get("/api/profile", headers=auth)).json()["ask_again"] is False
    monkeypatch.setattr(settings.operator, "host_country", "ארץ אחרת")
    assert (await client.get("/api/profile", headers=auth)).json()["ask_again"] is True
    refused = await client.put("/api/profile", headers=auth, json=old)
    assert (refused.status_code, refused.json()["detail"]) == (409, {"code": "consent_changed"})
    assert (await client.put("/api/profile", headers=auth, json=said(VIEWS, saved["revision"]))).json()["ask_again"] is False


async def test_withdrawing_deletes_the_answers_with_it(client, auth, storing, db, monkeypatch):
    await client.put("/api/profile", headers=auth, json=said())
    # Also on a server that no longer keeps any.
    monkeypatch.setattr(settings.security, "answers_key", SecretStr(""))
    assert (await client.delete("/api/profile", headers=auth)).status_code == 204
    assert (await client.get("/api/profile", headers=auth)).json() is None
    assert await db.scalar(select(CitizenAnswers)) is None
    assert (await db.scalar(select(CitizenConsent))).withdrawn_at is not None
    # Again changes nothing.
    assert (await client.delete("/api/profile", headers=auth)).status_code == 204
    assert [(d.citizen_id, d.what.value) for d in await db.scalars(select(CitizenDeletion))] == [(1, "answers")]


async def test_old_deletions_are_forgotten(client, auth, storing, db):
    db.add_all(CitizenDeletion(citizen_id=n, what="account", deleted_at=datetime.now(timezone.utc) - timedelta(days=n)) for n in (7, 9))
    await db.commit()
    await client.put("/api/profile", headers=auth, json=said())
    await client.delete("/api/profile", headers=auth)
    assert sorted(await db.scalars(select(CitizenDeletion.citizen_id))) == [1, 7]


async def test_an_older_device_never_replaces_newer_answers_unseen(client, google):  # noqa: F811
    await sign_in(client)
    first = (await client.put("/api/profile", json=said())).json()["revision"]
    second = (await client.put("/api/profile", json=said(OTHER, first))).json()["revision"]
    # One that saw the first, one that saw none, and one whose answers were deleted meanwhile.
    for seen in (first, None):
        refused = await client.put("/api/profile", json=said(VIEWS, seen))
        assert (refused.status_code, refused.json()) == (409, {"detail": {"code": "other_answers"}})
    assert (await client.get("/api/profile")).json()["positions"] == OTHER
    await client.delete("/api/profile")
    assert (await client.put("/api/profile", json=said(VIEWS, second))).status_code == 409


async def test_whoever_signed_out_meanwhile_is_told_nothing_of_the_account(client, google):  # noqa: F811
    await sign_in(client)
    old = {"Authorization": f"Bearer {client.cookies['golden_session']}"}
    await client.put("/api/profile", json=said(OTHER))
    assert (await client.post("/api/auth/logout-everywhere")).status_code == 204
    for answer in (await client.put("/api/profile", json=said(), headers=old), await client.get("/api/profile", headers=old),
                   await client.get("/api/auth/me/everything", headers=old)):
        assert answer.status_code == 401 and "economy" not in answer.text and "other_answers" not in answer.text


async def test_a_lost_key_asks_to_answer_again(client, auth, storing, monkeypatch):
    revision = (await client.put("/api/profile", headers=auth, json=said())).json()["revision"]
    monkeypatch.setattr(settings.security, "answers_key", key())
    unread = await client.get("/api/profile", headers=auth)
    assert (unread.status_code, unread.json()["positions"]) == (200, None)
    assert (await client.put("/api/profile", headers=auth, json=said(OTHER, revision))).json()["positions"] == OTHER


async def test_everything_that_is_kept_can_be_seen(client, google):  # noqa: F811
    await sign_in(client)
    await client.put("/api/profile", json=said())
    answer = await client.get("/api/auth/me/everything")
    everything = answer.json()
    assert (everything["email"], everything["full_name"], everything["phone"], everything["signs_in_with_google"]) == ("one@example.com", "אחת", None, True)
    assert everything["answers"]["positions"] == VIEWS and everything["consents"][0]["withdrawn_at"] is None
    assert answer.headers["cache-control"] == "no-store"
    assert (await client.delete("/api/auth/me")).status_code == 204


async def test_old_deletions_are_forgotten_every_day(db, monkeypatch):
    naps = []

    async def a_day(seconds):
        assert not (await db.scalars(select(CitizenDeletion))).all()
        naps.append(seconds)
        if len(naps) == 2:
            raise asyncio.CancelledError
        db.add(CitizenDeletion(citizen_id=5, what="account", deleted_at=datetime.now(timezone.utc) - timedelta(days=9)))
        await db.commit()
    db.add(CitizenDeletion(citizen_id=4, what="account", deleted_at=datetime.now(timezone.utc) - timedelta(days=9)))
    await db.commit()
    monkeypatch.setattr(main.asyncio, "sleep", a_day)
    with pytest.raises(asyncio.CancelledError):
        await main._forget_daily()
    assert naps == [86400, 86400]
