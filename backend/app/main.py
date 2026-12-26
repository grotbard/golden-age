import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .configuration import settings
from .db import get_db_handler
from .routers import auth, laws, profile

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("golden-age")


async def _run_migrations() -> None:
    """Apply Alembic migrations in-process.

    Only for platforms with no pre-deploy hook (Render's free plan). Alembic
    is synchronous, so it runs in a worker thread to keep the event loop free.
    """
    import asyncio
    from alembic import command
    from alembic.config import Config

    def upgrade() -> None:
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
        cfg.attributes["configure_logger"] = False
        command.upgrade(cfg, "head")

    log.info("Applying database migrations")
    await asyncio.to_thread(upgrade)
    log.info("Migrations up to date")


@asynccontextmanager
async def lifespan(app: FastAPI):
    handler = get_db_handler()
    log.info("Connecting to %s", handler.config.safe_url)

    # Development always migrates, so its schema never drifts from Alembic's.
    if settings.run_migrations or settings.app_env == "development":
        await _run_migrations()

    log.info("Golden Age API ready (env=%s)", settings.app_env)
    yield
    await handler.dispose()


app = FastAPI(
    title="Golden Age API",
    description="Israeli legislation, explained and matched to your views",
    version="1.0.0",
    lifespan=lifespan,
)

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
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth.router)
app.include_router(laws.router)
app.include_router(profile.router)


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
    static_dir = settings.static_dir
    assert static_dir is not None  # guarded by serve_frontend

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        """Serve built assets, falling back to index.html for SPA routes."""
        candidate = (static_dir / full_path).resolve()
        # Only serve files genuinely inside the build directory.
        if (
            full_path
            and candidate.is_file()
            and candidate.is_relative_to(static_dir.resolve())
        ):
            return FileResponse(candidate)
        return FileResponse(static_dir / "index.html")

    log.info("Serving frontend from %s", static_dir)
