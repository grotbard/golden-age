import logging

from alembic import command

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
