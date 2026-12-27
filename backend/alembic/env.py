import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy import pool

from app.configuration import settings
from app.models import Base
from scripts.target import confirm_target

config = context.config
config.set_main_option("sqlalchemy.url", settings.database.url.replace("%", "%%"))  # % is special there

# fileConfig disables existing loggers, so the API opts out when it migrates
# in-process; otherwise its own errors would never be logged.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Typed commands that change the database must name it: alembic -x db=NAME …
# The API sets no command line when it migrates on startup (GOLDEN_RUN_MIGRATIONS).
command = getattr(config.cmd_opts, "cmd", None)
if command and command[0].__name__ in {"upgrade", "downgrade", "stamp"} and not context.is_offline_mode():
    confirm_target(context.get_x_argument(as_dictionary=True).get("db"), how="-x db=")


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database.url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
