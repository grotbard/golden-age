import logging

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app import main
from app.configuration import settings


async def test_in_process_migration_keeps_loggers(monkeypatch):
    # The migrations are Postgres-only; `current` still runs alembic/env.py,
    # which is where logging would be reconfigured.
    monkeypatch.setattr(settings.database, "url", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setattr(command, "upgrade", lambda cfg, _revision: command.current(cfg))
    root = logging.getLogger()
    monkeypatch.setattr(root, "level", logging.INFO)

    await main._run_migrations()

    assert not main.log.disabled
    assert not logging.getLogger("uvicorn.error").disabled
    assert root.level == logging.INFO


async def _start(monkeypatch, run_migrations: bool) -> list[str]:
    """Start the API in development, and return the migration commands it ran."""
    ran = []
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "run_migrations", run_migrations)
    monkeypatch.setattr(command, "upgrade", lambda _cfg, revision: ran.append(revision))
    async with main.lifespan(main.app):
        pass
    return ran


async def test_development_alone_never_migrates(db, monkeypatch, caplog):
    assert await _start(monkeypatch, run_migrations=False) == []
    assert "Nothing was changed" in caplog.text
    assert "alembic -x db=:memory: upgrade head" in caplog.text


async def test_migrates_only_when_asked(db, monkeypatch):
    assert await _start(monkeypatch, run_migrations=True) == ["head"]


async def test_says_nothing_when_the_schema_is_current(db, monkeypatch, caplog):
    head = ScriptDirectory.from_config(main._alembic()).get_current_head()
    await db.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
    await db.execute(text("INSERT INTO alembic_version VALUES (:head)"), {"head": head})
    await db.commit()
    await _start(monkeypatch, run_migrations=False)
    assert "schema" not in caplog.text
