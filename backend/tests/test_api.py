from sqlalchemy import func, select

from app.models import PoliticalProfile

VIEWS = {"economy": {"position": 2, "importance": 1}}


async def test_profile_requires_login(client):
    assert (await client.get("/api/profile")).status_code == 401


async def test_profile_lifecycle(client, auth, db):
    assert (await client.get("/api/profile", headers=auth)).json() is None

    refused = await client.put("/api/profile", headers=auth, json={"positions": VIEWS, "consent": False})
    assert refused.status_code == 400
    assert await db.scalar(select(func.count()).select_from(PoliticalProfile)) == 0

    saved = await client.put("/api/profile", headers=auth, json={"positions": VIEWS, "consent": True})
    assert saved.status_code == 200
    assert (await client.get("/api/profile", headers=auth)).json()["positions"] == VIEWS

    assert (await client.delete("/api/profile", headers=auth)).status_code == 204
    assert (await client.get("/api/profile", headers=auth)).json() is None


async def test_unknown_axis_rejected(client, auth):
    body = {"positions": {"nope": {"position": 1, "importance": 1}}, "consent": True}
    assert (await client.put("/api/profile", headers=auth, json=body)).status_code == 422


async def test_deleting_account_deletes_views(client, auth, db):
    await client.put("/api/profile", headers=auth, json={"positions": VIEWS, "consent": True})
    assert (await client.delete("/api/auth/me", headers=auth)).status_code == 204
    assert await db.scalar(select(func.count()).select_from(PoliticalProfile)) == 0
    assert (await client.get("/api/auth/me", headers=auth)).status_code == 401


async def test_google_callback_rejects_forged_state(client):
    res = await client.get("/api/auth/google/callback?code=x&state=forged")
    assert res.status_code == 400
