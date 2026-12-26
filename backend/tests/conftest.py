import os
import secrets

os.environ["GOLDEN_APP_ENV"] = "test"
os.environ["GOLDEN_DB__URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["GOLDEN_SECURITY__SECRET_KEY"] = secrets.token_urlsafe(32)

import httpx
import pytest_asyncio

from app.configuration import DatabaseSettings, settings
from app.db import DatabaseHandler, set_db_handler
from app.main import app
from app.models import Base, User
from app.security import create_session_token


@pytest_asyncio.fixture
async def db():
    handler = DatabaseHandler(DatabaseSettings(url="sqlite+aiosqlite:///:memory:"))
    async with handler.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    set_db_handler(handler)
    async with handler.session() as session:
        yield session
    set_db_handler(None)
    await handler.dispose()


@pytest_asyncio.fixture
async def client(db):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers={"Origin": settings.frontend_url}) as c:
        yield c


@pytest_asyncio.fixture
async def auth(db):
    user = User(email="a@example.com", google_sub="g1", full_name="Test")
    db.add(user)
    await db.commit()
    return {"Authorization": f"Bearer {create_session_token(user)}"}
