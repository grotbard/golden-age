import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders

from .configuration import settings
from .consent import missing_for_storing
from .db import DatabaseHandler, get_db_handler
from .forgetting import forget_old_deletions
from .kept import build_all
from .routers import admin, auth, laws, pictures, profile, roles, sync, trends, votes
from .security import from_our_site
from .site import ASK, add_site
from .sync import allowed as sync_allowed, sync_forever

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("golden-age")


class NoSignInDetails(logging.Filter):
    """Google sends people back with a one-time code in the address, and maybe their organisation's
    domain. The server's list of requests keeps only the address itself, without what follows it."""

    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn's own arguments: who asked, the method, the full address, the version, the status.
        if isinstance(record.args, tuple) and len(record.args) == 5:
            who, method, address, *rest = record.args
            if str(address).startswith("/api/auth/"):
                record.args = (who, method, str(address).partition("?")[0], *rest)
        return True


logging.getLogger("uvicorn.access").addFilter(NoSignInDetails())


def _alembic() -> Config:
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "alembic"))
    config.attributes["configure_logger"] = False
    return config


async def _run_migrations() -> None:
    """Apply Alembic migrations in-process.

    Only for platforms with no pre-deploy hook (Render's free plan). Alembic
    is synchronous, so it runs in a worker thread to keep the event loop free.
    """
    log.info("Applying database migrations")
    await asyncio.to_thread(command.upgrade, _alembic(), "head")
    log.info("Migrations up to date")


async def _warn_if_schema_differs(handler: DatabaseHandler) -> None:
    """Only reads. Changing the schema is left to a command that names its database."""
    head = ScriptDirectory.from_config(_alembic()).get_current_head()
    try:
        async with handler.engine.connect() as connection:
            current = await connection.run_sync(
                lambda sync: MigrationContext.configure(sync).get_current_revision()
            )
    except (OSError, SQLAlchemyError) as exc:
        log.error("Could not read the database's schema version: %s", exc)
        return
    if current != head:
        log.error(
            "The database schema is at %s and this code needs %s, so requests may fail. "
            "Nothing was changed. To update it: .venv/bin/alembic -x db=%s upgrade head",
            current or "no version", head, make_url(handler.config.url).database,
        )


async def _forget_daily() -> None:
    """At the start and once a day, since the notice to citizens says how long deletions are remembered."""
    while True:
        try:
            async with get_db_handler().session() as db:
                await forget_old_deletions(db)
                await db.commit()
        except (OSError, SQLAlchemyError) as exc:
            log.error("Could not clear old deletions: %s", type(exc).__name__)
        await asyncio.sleep(24 * 60 * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    handler = get_db_handler()
    log.info("Connecting to %s", handler.config.safe_url)

    # Never by default: starting a branch would change whatever database is set.
    if settings.run_migrations:
        await _run_migrations()
    else:
        await _warn_if_schema_differs(handler)

    if missing := missing_for_storing():
        log.info("Answers of citizens are not kept here. Missing: %s", ", ".join(missing))

    log.info("Golden Age API ready (env=%s)", settings.app_env)
    # Next to the site too, so a health check is answered at once. The thread that builds may hold
    # Python for only this long at a time: with the usual 5 ms a slow server answers after seconds.
    sys.setswitchinterval(0.0005)
    building = asyncio.create_task(build_all())
    forgetting = asyncio.create_task(_forget_daily())
    # Next to the site, never before it: the feed can be slow or down.
    syncing = asyncio.create_task(sync_forever()) if sync_allowed() else None
    yield
    for task in filter(None, (building, forgetting, syncing)):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await handler.dispose()


app = FastAPI(
    title="Golden Age API",
    description="Israeli legislation, explained and matched to your views",
    version="1.0.0",
    lifespan=lifespan,
)

# The text of these errors can hold what was being saved or sent, and that can be
# someone's political views. So they are caught here, before the server logs them.

@app.exception_handler(SQLAlchemyError)
async def database_failed(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    log.error(
        "Database error on %s %s: %s (%s) in: %s", request.method, request.url.path, type(exc).__name__,
        getattr(getattr(exc, "orig", None), "sqlstate", None), getattr(exc, "statement", None),
    )
    return JSONResponse({"detail": "Database error"}, status.HTTP_500_INTERNAL_SERVER_ERROR)


@app.exception_handler(ResponseValidationError)
async def answer_invalid(request: Request, exc: ResponseValidationError) -> JSONResponse:
    log.error(
        "Invalid response to %s %s: %s", request.method, request.url.path, sorted({e["type"] for e in exc.errors()}),
    )
    return JSONResponse({"detail": "Invalid response"}, status.HTTP_500_INTERNAL_SERVER_ERROR)


@app.exception_handler(RequestValidationError)
async def request_invalid(request: Request, exc: RequestValidationError) -> Response:
    if any(error["loc"][0] == "path" for error in exc.errors()):
        # An address like /api/laws/x can't exist, so it is missing like any other.
        return JSONResponse({"detail": "Not found"}, status.HTTP_404_NOT_FOUND)
    if request.url.path.startswith("/api/profile"):
        # The usual answer repeats what was sent, and that is someone's political views.
        return JSONResponse({"detail": "Invalid answers"}, status.HTTP_422_UNPROCESSABLE_ENTITY)
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def only_from_our_site(request: Request, call_next):
    # The routes that need the admin key take requests from anywhere, and only from who has it.
    if not admin.is_admin(request.scope) and not from_our_site(request):
        return JSONResponse({"detail": "Request from another site"}, status.HTTP_403_FORBIDDEN)
    return await call_next(request)


@app.middleware("http")
async def cache_rules(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/auth", "/api/profile")):
        # Nothing personal stays in the browser's cache on a shared computer.
        response.headers["Cache-Control"] = "no-store"
    # Without a rule the browser decides by itself how long to keep an answer.
    response.headers.setdefault("Cache-Control", ASK)
    return response


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Headers that only make sense once TLS terminates in front of us.

    HSTS matters most: without it a browser that tries http:// first sends
    one unencrypted request — carrying the session cookie, or a password on
    a login POST — before the redirect to https. Only sent in production,
    since pinning localhost to https would break development.
    """
    response = await call_next(request)
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


class Cors(CORSMiddleware):
    """No page of any site, not even ours, may call the routes that need the admin key."""

    async def __call__(self, scope, receive, send) -> None:
        if admin.is_admin(scope):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)


app.add_middleware(
    Cors,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class NoIndex:
    """With GOLDEN_NOINDEX, asks search engines to leave out every answer. Not in robots.txt: a page
    that may not be read can still be listed by its address, and this would never be seen."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        async def marked(message) -> None:
            if message["type"] == "http.response.start" and settings.noindex:
                MutableHeaders(scope=message)["X-Robots-Tag"] = "noindex, nofollow"
            await send(message)
        await self.app(scope, receive, marked)


# Last, so it is outside the others and marks their answers too.
app.add_middleware(NoIndex)


app.include_router(auth.router)
app.include_router(laws.router)
app.include_router(admin.router)
app.include_router(profile.router)
app.include_router(votes.router)
app.include_router(roles.router)
app.include_router(trends.router)
app.include_router(pictures.router)
app.include_router(sync.router)


@app.get("/api/health")
async def health() -> dict:
    """Liveness: the process is up. Cheap enough for frequent polling."""
    return {"status": "ok", "env": settings.app_env}


@app.get("/api/ready")
async def ready(response: Response) -> dict:
    """Readiness: the database is actually reachable."""
    healthy = await get_db_handler().healthcheck()
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if healthy else "degraded", "database": healthy}


# ---------------------------------------------------------------------------
# Optional single-origin mode.
#
# With GOLDEN_STATIC_DIR pointing at a built SPA, this process serves the
# frontend too. Same origin means no CORS and no cross-site cookie, which
# matters on hosts like *.onrender.com: those subdomains are separate sites,
# so a SameSite=Lax session cookie set by the API would never be sent by the
# web app. Mounted last so it cannot shadow /api.
# ---------------------------------------------------------------------------
if settings.serve_frontend:
    assert settings.static_dir is not None  # guarded by serve_frontend
    add_site(app, settings.static_dir)
    log.info("Serving frontend from %s", settings.static_dir)
