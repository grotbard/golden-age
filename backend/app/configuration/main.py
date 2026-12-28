"""Typed settings, grouped by concern and loaded from the environment.

Every group is a nested model with its own prefix, so related values stay
together and Helm can set them one by one:

    GOLDEN_DB__URL, GOLDEN_DB__POOL_SIZE
    GOLDEN_GOOGLE__CLIENT_ID
    GOLDEN_SECURITY__SECRET_KEY

Flat legacy names (DATABASE_URL, SECRET_KEY, GOOGLE_CLIENT_ID…) are still
honoured as aliases so an existing .env keeps working.

Precedence follows the order in each AliasChoices list, not the source: a
canonical GOLDEN_* value wins over its legacy alias even when the legacy one
comes from the process environment and the canonical one from .env. Prefer
the canonical names when overriding for a script or a test run.
"""

import os
import secrets as _secrets
from enum import StrEnum
from pathlib import Path
from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_present(*names: str) -> bool:
    """True when any of these environment variables holds a non-empty value."""
    return any(os.environ.get(name, "").strip() for name in names)


class AppEnv(StrEnum):
    development = "development"
    test = "test"
    production = "production"


_BASE_CONFIG = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    env_nested_delimiter="__",
    extra="ignore",
)


class DatabaseSettings(BaseSettings):
    """Postgres connection and pool sizing."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_DB__")

    # No default: a forgotten address must stop, never reach a real database.
    # get_settings() refuses a blank one.
    url: str = Field(
        default="",
        validation_alias=AliasChoices("url", "GOLDEN_DB__URL", "DATABASE_URL"),
        description="SQLAlchemy async URL, e.g. postgresql+asyncpg://user:pw@host/db",
    )
    pool_size: int = Field(default=5, ge=1, le=100)
    max_overflow: int = Field(default=10, ge=0, le=100)
    pool_timeout_seconds: int = Field(default=30, ge=1)
    pool_recycle_seconds: int = Field(default=1800, ge=-1)
    # Costs one round trip per checkout but survives a database restart.
    pool_pre_ping: bool = True
    echo_sql: bool = False

    @field_validator("url", mode="after")
    @classmethod
    def _ensure_async_driver(cls, value: str) -> str:
        """Accept the plain URLs managed hosts hand out.

        Render, Heroku and friends expose `postgresql://` (or `postgres://`),
        but SQLAlchemy's async engine needs an async driver in the scheme.
        Rewriting here means the platform value can be used verbatim.
        """
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix) :]
        return value

    @computed_field
    @property
    def is_sqlite(self) -> bool:
        return self.url.startswith("sqlite")

    @computed_field
    @property
    def safe_url(self) -> str:
        """URL with any password masked, for logs."""
        try:
            scheme, rest = self.url.split("://", 1)
        except ValueError:
            return self.url
        if "@" not in rest:
            return self.url
        creds, host = rest.rsplit("@", 1)
        user = creds.split(":", 1)[0]
        return f"{scheme}://{user}:***@{host}"


class SecuritySettings(BaseSettings):
    """Session signing and cookie behaviour."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_SECURITY__")

    # Generated per process when unset: good enough for a dev run, and it
    # cannot be a known constant baked into the image. Sessions do not
    # survive a restart without an explicit key, which is the intended hint.
    secret_key: SecretStr = Field(
        default_factory=lambda: SecretStr(_secrets.token_urlsafe(64)),
        validation_alias=AliasChoices(
            "secret_key", "GOLDEN_SECURITY__SECRET_KEY", "SECRET_KEY"
        ),
        description="Signs session JWTs. Required in production.",
    )
    # Opens the routes that add laws and set their tags. They are off without it, or when it is
    # shorter than security.SHORTEST_KEY.
    admin_key: SecretStr = SecretStr("")
    # Encrypts the answers of citizens: 32 bytes as base64. Apart from secret_key, and never in the
    # database or its backups. Without it answers aren't kept. Lost, the saved ones can't be read.
    answers_key: SecretStr = SecretStr("")
    # The one before it, which only reads.
    answers_old_key: SecretStr = SecretStr("")
    session_cookie_name: str = "golden_session"
    # The privacy page says 14 days at most, so a longer time needs another text there.
    session_ttl_hours: int = Field(default=24 * 14, ge=1, le=24 * 14)
    # Force the Secure cookie flag independently of app_env, for a proxy
    # that terminates TLS (Render, Fly, Heroku) while the app sees plain HTTP.
    cookie_secure: bool | None = Field(
        default=None,
        description="None follows app_env; set true behind an HTTPS proxy.",
    )


class OperatorSettings(BaseSettings):
    """Who runs the site, for the notices about personal data. Without all of them nobody can join,
    and answers aren't kept. The site owner decides what they say."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_OPERATOR__")

    name: str = ""
    contact: str = ""
    # Who holds the database for us, and where.
    host: str = ""
    host_country: str = ""
    # The company itself, as in "חברה אמריקאית": only the second word.
    host_company: str = ""
    # The longest that any backup is kept.
    backup_days: int = Field(default=7, ge=1, le=7)


class GoogleOAuthSettings(BaseSettings):
    """Google sign-in credentials. Blank disables the member login."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_GOOGLE__")

    client_id: str = Field(
        default="",
        validation_alias=AliasChoices(
            "client_id", "GOLDEN_GOOGLE__CLIENT_ID", "GOOGLE_CLIENT_ID"
        ),
    )
    client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices(
            "client_secret", "GOLDEN_GOOGLE__CLIENT_SECRET", "GOOGLE_CLIENT_SECRET"
        ),
    )

    @computed_field
    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret.get_secret_value())


class KnessetSettings(BaseSettings):
    """The Knesset's public OData feed (no key required)."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_KNESSET__")

    base_url: str = "https://knesset.gov.il/OdataV4/ParliamentInfo"
    timeout_seconds: float = Field(default=60, ge=1)


class SyncSettings(BaseSettings):
    """The task inside the API that reads the Knesset's feed every day."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_SYNC__")

    enabled: bool = False
    # The name of the database it may write to. It runs only when the API is
    # connected to that one, as the commands do with --db.
    database: str = ""


class AiSettings(BaseSettings):
    """Law analysis, run by hand through the logged-in Claude Code CLI."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_AI__")

    model: str = "claude-opus-5-6"


class Settings(BaseSettings):
    """Root settings object. Use the `settings` singleton below."""

    model_config = _BASE_CONFIG | SettingsConfigDict(env_prefix="GOLDEN_")

    app_env: AppEnv = Field(
        default=AppEnv.development,
        validation_alias=AliasChoices("app_env", "GOLDEN_APP_ENV", "APP_ENV"),
    )
    frontend_url: str = Field(
        default="http://localhost:5173",
        validation_alias=AliasChoices(
            "frontend_url", "GOLDEN_FRONTEND_URL", "FRONTEND_URL"
        ),
    )
    public_api_url: str = Field(
        default="http://localhost:8000",
        validation_alias=AliasChoices(
            "public_api_url", "GOLDEN_PUBLIC_API_URL", "PUBLIC_API_URL"
        ),
    )
    # When set, the API also serves the built SPA from this directory, so a
    # single-origin deployment needs no CORS and no cross-site cookie.
    static_dir: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("static_dir", "GOLDEN_STATIC_DIR"),
    )
    # Run Alembic migrations during startup. For hosts without a pre-deploy
    # hook (Render's free plan); prefer a real pre-deploy step where available,
    # since this serialises behind the first boot of each instance.
    run_migrations: bool = Field(
        default=False,
        validation_alias=AliasChoices("run_migrations", "GOLDEN_RUN_MIGRATIONS"),
    )

    # Knesset bill id of the law the home page explains the site with. The site
    # owner picks it; without one the home page has no example.
    example_bill: str | None = Field(
        default=None,
        validation_alias=AliasChoices("example_bill", "GOLDEN_EXAMPLE_BILL"),
    )

    # Ask search engines to leave the site out, until it is announced.
    noindex: bool = False

    # Shows the parties' logos. Without it their names are written. The site's owner decides, since many
    # logos are trademarks.
    party_logos: bool = False

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    google: GoogleOAuthSettings = Field(default_factory=GoogleOAuthSettings)
    operator: OperatorSettings = Field(default_factory=OperatorSettings)
    knesset: KnessetSettings = Field(default_factory=KnessetSettings)
    sync: SyncSettings = Field(default_factory=SyncSettings)
    ai: AiSettings = Field(default_factory=AiSettings)

    @computed_field
    @property
    def is_production(self) -> bool:
        return self.app_env is AppEnv.production

    def missing_production_config(self) -> list[str]:
        """Names of required settings that production must not run without."""
        if self.app_env is not AppEnv.production:
            return []
        missing: list[str] = []
        if not _env_present("GOLDEN_SECURITY__SECRET_KEY", "SECRET_KEY"):
            missing.append("SECRET_KEY (or GOLDEN_SECURITY__SECRET_KEY)")
        if not _env_present("GOLDEN_DB__URL", "DATABASE_URL"):
            missing.append("DATABASE_URL (or GOLDEN_DB__URL)")
        return missing

    @property
    def cookie_secure(self) -> bool:
        """Whether to set the Secure flag on the session cookie."""
        if self.security.cookie_secure is not None:
            return self.security.cookie_secure
        return self.is_production

    @property
    def serve_frontend(self) -> bool:
        """True when a built SPA sits next to the API and should be served."""
        return self.static_dir is not None and self.static_dir.is_dir()

    @property
    def google_redirect_uri(self) -> str:
        """Must match the redirect URI registered in the Google console."""
        return f"{self.public_api_url}/api/auth/google/callback"


class ConfigurationError(SystemExit):
    """Configuration is missing that nothing may run without.

    A SystemExit, so a command prints the message alone, with no traceback.
    """


@lru_cache
def get_settings() -> Settings:
    """Cached accessor; clear the cache in tests that change the environment.

    Raises ConfigurationError without a database address, and in production
    when a required secret is absent.
    The check lives here rather than in a validator so pydantic does not echo
    the raw settings — including secrets — into the error message.
    """
    loaded = Settings()
    missing = loaded.missing_production_config()
    if missing:
        raise ConfigurationError(
            "Missing required configuration in production: "
            + ", ".join(missing)
            + ". Set it in the environment or, on Kubernetes, in the Secret "
            "referenced by the Helm chart."
        )
    if not loaded.database.url.strip():
        raise ConfigurationError(
            "No database address, so nothing was run. Set GOLDEN_DB__URL, or run "
            "from backend/ with a .env there (setup.sh creates one)."
        )
    return loaded


settings = get_settings()
