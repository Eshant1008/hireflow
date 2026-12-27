from pathlib import Path
from typing import List, Literal
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_URL = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'hireflow.db').as_posix()}"
DEFAULT_UPLOAD_DIR = str(BACKEND_DIR / "uploads" / "resumes")


class Settings(BaseSettings):
    PROJECT_NAME: str = "HireFlow Backend API"
    API_V1_STR: str = "/api/v1"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | test | production
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Database (SQLite absolute default for local dev; PostgreSQL postgresql+asyncpg://... for prod)
    DATABASE_URL: str = DEFAULT_SQLITE_URL
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    SQL_ECHO: bool = False

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # File Storage
    STORAGE_BACKEND: Literal["local", "s3", "vercel_blob"] = "local"
    UPLOAD_DIR: str = DEFAULT_UPLOAD_DIR
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_UPLOAD_EXTENSIONS: List[str] = [".pdf", ".docx", ".txt"]
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ENDPOINT_URL: str = ""
    VERCEL_BLOB_PREFIX: str = "resumes"
    VERCEL_BLOB_ACCESS: Literal["private"] = "private"

    # Document Extraction & OCR (CPU-only Tesseract, zero LLM dependencies)
    OCR_ENABLED: bool = True
    OCR_LANGUAGES: str = "eng"
    OCR_DPI: int = 200
    OCR_MAX_DPI: int = 300
    OCR_MAX_PIXELS: int = 16_000_000  # e.g., 4000x4000 px ceiling per page
    OCR_PAGE_TIMEOUT_SECONDS: float = 15.0
    OCR_TOTAL_TIMEOUT_SECONDS: float = 90.0
    OCR_MAX_CONCURRENCY: int = 2
    OCR_MIN_NATIVE_CHARS: int = 40
    OCR_MIN_IMAGE_COVERAGE: float = 0.25
    OCR_REVIEW_CONFIDENCE_THRESHOLD: float = 0.70

    # AI / Gemini Configuration (never hardcode secrets)
    GEMINI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.6-flash"
    GEMINI_TIMEOUT_SECONDS: float = 45.0
    GEMINI_MAX_RETRIES: int = 4
    GEMINI_MAX_CONCURRENCY: int = 4
    REDACT_PII_BEFORE_AI: bool = True

    # Authentication & Authorization
    AUTH_ENABLED: bool = True
    AUTH_SECRET_KEY: str = ""
    SESSION_TTL_HOURS: int = 24
    SESSION_COOKIE_NAME: str = "hireflow_session"
    SESSION_COOKIE_SECURE: bool = False
    ORGANIZATION_NAME: str = "Default Organization"

    # Privacy & Operational Controls
    ENABLE_DEMO_ENDPOINT: bool = True
    DATA_RETENTION_DAYS: int = 365
    AUTO_CREATE_TABLES_ON_STARTUP: bool = True

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def is_demo_allowed(self) -> bool:
        return (not self.is_production) and self.ENABLE_DEMO_ENDPOINT

    @property
    def effective_gemini_api_key(self) -> str:
        return (self.GEMINI_API_KEY or self.GOOGLE_API_KEY or "").strip()

    @property
    def normalized_database_url(self) -> tuple[str, dict]:
        """
        Normalize postgres:// / postgresql:// URLs (e.g. Neon / Vercel Marketplace)
        to SQLAlchemy asyncpg format and translate sslmode/channel_binding into connect_args.
        """
        from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

        url = (self.DATABASE_URL or "").strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]

        connect_args: dict = {}
        if url.startswith("postgresql+asyncpg://"):
            parts = urlsplit(url)
            qs = parse_qsl(parts.query, keep_blank_values=True)
            kept = []
            for k, v in qs:
                kl = k.lower()
                if kl == "sslmode":
                    if v.lower() in {"require", "verify-full", "verify-ca", "prefer"}:
                        connect_args["ssl"] = "require"
                elif kl == "channel_binding":
                    # asyncpg does not accept libpq's channel_binding keyword arg
                    continue
                else:
                    kept.append((k, v))
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))
        return url, connect_args

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.is_production:
            if self.DEBUG:
                raise ValueError("DEBUG must be False when ENVIRONMENT=production.")
            if self.SQL_ECHO:
                raise ValueError("SQL_ECHO must be False when ENVIRONMENT=production.")
            if not self.AUTH_ENABLED:
                raise ValueError("AUTH_ENABLED must be True when ENVIRONMENT=production.")
            if len(self.AUTH_SECRET_KEY or "") < 32:
                raise ValueError("AUTH_SECRET_KEY must be at least 32 characters in production.")
            if any("localhost" in o or "127.0.0.1" in o for o in self.CORS_ORIGINS):
                # Keep explicit error so prod never ships wildcard/localhost CORS accidentally
                raise ValueError("CORS_ORIGINS must not contain localhost/127.0.0.1 in production.")
            if "*" in self.CORS_ORIGINS:
                raise ValueError("CORS_ORIGINS must not contain wildcard '*' in production.")
            if self.DATABASE_URL.startswith("sqlite"):
                raise ValueError("SQLite is not recommended for production; configure a PostgreSQL DATABASE_URL.")
        return self


settings = Settings()
