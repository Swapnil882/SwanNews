from __future__ import annotations

from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
DATA_DIR: Path = BASE_DIR / "data"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
ARTIFACTS_DIR: Path = BASE_DIR / "artifacts"
ENV_FILE: Path = BASE_DIR / ".env"
DEFAULT_DB_PATH: str = "data/fnd.db"


def _resolve_sqlite_url(raw_path: str, base_dir: Path) -> str:
    cleaned = (raw_path or "").strip() or DEFAULT_DB_PATH
    if "://" in cleaned:
        return cleaned
    path = Path(cleaned)
    if not path.is_absolute():
        path = base_dir / path
    return f"sqlite:///{path.resolve().as_posix()}"


def _build_postgres_url(
    host: str, port: int, db_name: str, user: str, password: str
) -> str:
    encoded_user = quote_plus(user)
    if password:
        auth = f"{encoded_user}:{quote_plus(password)}"
    else:
        auth = encoded_user
    return f"postgresql+psycopg2://{auth}@{host}:{port}/{db_name}"


def _resolve_database_url(
    explicit_url: str,
    db_engine: str,
    pg_host: str,
    pg_port: int,
    pg_db: str,
    pg_user: str,
    pg_password: str,
    sqlite_path: str,
    base_dir: Path,
) -> str:
    candidate = (explicit_url or "").strip()
    if candidate:
        if candidate.startswith("postgres://"):
            return "postgresql+psycopg2://" + candidate[len("postgres://") :]
        return candidate
    if (db_engine or "sqlite").strip().lower() == "postgresql":
        return _build_postgres_url(pg_host, pg_port, pg_db, pg_user, pg_password)
    return _resolve_sqlite_url(sqlite_path, base_dir)


try:
    from pydantic import Field
    from pydantic_settings import BaseSettings, SettingsConfigDict

    class Settings(BaseSettings):
        """Application settings loaded from backend/.env and environment variables."""

        model_config = SettingsConfigDict(
            env_file=str(ENV_FILE),
            env_file_encoding="utf-8",
            case_sensitive=False,
            extra="ignore",
        )

        # App
        APP_NAME: str = Field(default="SwanNews")
        APP_ENV: str = Field(default="development")
        DEBUG: bool = Field(default=False)
        HOST: str = Field(default="127.0.0.1")
        PORT: int = Field(default=8000, ge=1, le=65535)

        # Paths
        BASE_DIR: Path = Field(default=BASE_DIR)
        DATA_DIR: Path = Field(default=DATA_DIR)
        PROCESSED_DATA_DIR: Path = Field(default=PROCESSED_DATA_DIR)
        ARTIFACTS_DIR: Path = Field(default=ARTIFACTS_DIR)

        # Database (explicit DATABASE_URL > DB_ENGINE=postgresql > SQLite DB_PATH)
        DATABASE_URL: str = Field(default="")
        DB_ENGINE: Literal["sqlite", "postgresql"] = Field(default="sqlite")
        POSTGRES_HOST: str = Field(default="127.0.0.1")
        POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
        POSTGRES_DB: str = Field(default="swannews")
        POSTGRES_USER: str = Field(default="postgres")
        POSTGRES_PASSWORD: str = Field(default="")
        DB_PATH: str = Field(default=DEFAULT_DB_PATH)
        DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
        DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=100)
        DB_POOL_RECYCLE: int = Field(default=1800, ge=60)

        # LLM Providers
        LLM_PROVIDER: Literal["auto", "gemini", "openai", "ollama", "fallback"] = Field(
            default="auto"
        )
        GEMINI_API_KEY: str = Field(default="")
        GEMINI_MODEL: str = Field(default="gemini-2.0-flash")
        OPENAI_API_KEY: str = Field(default="")
        OPENAI_MODEL: str = Field(default="gpt-4o-mini")
        OLLAMA_BASE_URL: str = Field(default="http://127.0.0.1:11434")
        OLLAMA_MODEL: str = Field(default="llama3.2")

        # Embeddings
        EMBEDDING_PROVIDER: Literal["tfidf", "gemini", "openai"] = Field(default="tfidf")

        # Scraper & CORS
        SCRAPE_INTERVAL_MINUTES: int = Field(default=0, ge=0)
        CORS_ORIGINS: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
        MAX_ARTICLES_PER_CHANNEL: int = Field(default=15, ge=1, le=100)
        FETCH_FULL_ARTICLE: bool = Field(default=True)

        @property
        def cors_origins_list(self) -> list[str]:
            return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

        @property
        def database_url(self) -> str:
            return _resolve_database_url(
                explicit_url=self.DATABASE_URL,
                db_engine=self.DB_ENGINE,
                pg_host=self.POSTGRES_HOST,
                pg_port=self.POSTGRES_PORT,
                pg_db=self.POSTGRES_DB,
                pg_user=self.POSTGRES_USER,
                pg_password=self.POSTGRES_PASSWORD,
                sqlite_path=self.DB_PATH,
                base_dir=self.BASE_DIR,
            )

        @property
        def db_dialect(self) -> str:
            url = self.database_url.lower()
            if url.startswith(("postgresql", "postgres")):
                return "postgresql"
            return "sqlite"

except ImportError:
    import os
    from dataclasses import dataclass

    def _load_dotenv_fallback(path: Path) -> None:
        if not path.exists():
            return
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        except OSError:
            pass

    _load_dotenv_fallback(ENV_FILE)

    def _env_bool(name: str, default: bool) -> bool:
        val = os.getenv(name)
        if val is None:
            return default
        return val.strip().lower() in {"1", "true", "yes", "on"}

    @dataclass
    class Settings:  # type: ignore[no-redef]
        APP_NAME: str = os.getenv("APP_NAME", "SwanNews")
        APP_ENV: str = os.getenv("APP_ENV", "development")
        DEBUG: bool = _env_bool("DEBUG", False)
        HOST: str = os.getenv("HOST", "127.0.0.1")
        PORT: int = int(os.getenv("PORT", "8000"))

        BASE_DIR: Path = BASE_DIR
        DATA_DIR: Path = DATA_DIR
        PROCESSED_DATA_DIR: Path = PROCESSED_DATA_DIR
        ARTIFACTS_DIR: Path = ARTIFACTS_DIR

        DATABASE_URL: str = os.getenv("DATABASE_URL", "")
        DB_ENGINE: str = os.getenv("DB_ENGINE", "sqlite").lower()
        POSTGRES_HOST: str = os.getenv("POSTGRES_HOST", "127.0.0.1")
        POSTGRES_PORT: int = int(os.getenv("POSTGRES_PORT", "5432"))
        POSTGRES_DB: str = os.getenv("POSTGRES_DB", "swannews")
        POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
        POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "")
        DB_PATH: str = os.getenv("DB_PATH", DEFAULT_DB_PATH)
        DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "5"))
        DB_MAX_OVERFLOW: int = int(os.getenv("DB_MAX_OVERFLOW", "10"))
        DB_POOL_RECYCLE: int = int(os.getenv("DB_POOL_RECYCLE", "1800"))

        LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "auto").lower()
        GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
        GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
        OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")

        EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "tfidf").lower()

        SCRAPE_INTERVAL_MINUTES: int = int(os.getenv("SCRAPE_INTERVAL_MINUTES", "0"))
        CORS_ORIGINS: str = os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        )
        MAX_ARTICLES_PER_CHANNEL: int = int(os.getenv("MAX_ARTICLES_PER_CHANNEL", "15"))
        FETCH_FULL_ARTICLE: bool = _env_bool("FETCH_FULL_ARTICLE", True)

        @property
        def cors_origins_list(self) -> list[str]:
            return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

        @property
        def database_url(self) -> str:
            return _resolve_database_url(
                explicit_url=self.DATABASE_URL,
                db_engine=self.DB_ENGINE,
                pg_host=self.POSTGRES_HOST,
                pg_port=self.POSTGRES_PORT,
                pg_db=self.POSTGRES_DB,
                pg_user=self.POSTGRES_USER,
                pg_password=self.POSTGRES_PASSWORD,
                sqlite_path=self.DB_PATH,
                base_dir=self.BASE_DIR,
            )

        @property
        def db_dialect(self) -> str:
            url = self.database_url.lower()
            if url.startswith(("postgresql", "postgres")):
                return "postgresql"
            return "sqlite"


settings = Settings()
