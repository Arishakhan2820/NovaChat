"""Application configuration.

All settings come from environment variables (or a local `.env` file) and are
validated once at startup by pydantic-settings. Nothing secret is hard-coded.
"""

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, PrivateAttr, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ directory (parent of the `app` package)
BASE_DIR: Path = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH: Path = BASE_DIR / "data" / "novachat.db"
DEFAULT_UPLOAD_DIR: Path = BASE_DIR / "data" / "uploads"
DEFAULT_CHROMA_DIR: Path = BASE_DIR / "data" / "chroma"

MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # NOVACHAT_ENV_FILE lets you point at another file (the tests point it at a file that does not exist)
        env_file=os.environ.get("NOVACHAT_ENV_FILE") or BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "NovaChat"
    app_version: str = "0.5.0"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_prefix: str = "/api"

    database_url: str = f"sqlite:///{DEFAULT_DB_PATH}"
    cors_origins: list[str] = Field(default_factory=list)

    # --- Authentication ---
    jwt_secret_key: str = ""
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    refresh_cookie_name: str = "novachat_refresh"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # --- Brute-force protection ---
    max_failed_login_attempts: int = Field(default=5, ge=1)
    lockout_minutes: int = Field(default=15, ge=1)
    rate_limit_login_max: int = Field(default=10, ge=1)
    rate_limit_login_window_seconds: int = Field(default=60, ge=1)
    rate_limit_register_max: int = Field(default=5, ge=1)
    rate_limit_register_window_seconds: int = Field(default=3600, ge=1)
    rate_limit_refresh_max: int = Field(default=30, ge=1)
    rate_limit_refresh_window_seconds: int = Field(default=60, ge=1)

    # --- Guest access ---
    guest_session_expire_hours: int = Field(default=24, ge=1, le=720)
    guest_session_header: str = "X-Guest-Session-Id"
    rate_limit_guest_create_max: int = Field(default=10, ge=1)
    rate_limit_guest_create_window_seconds: int = Field(default=60, ge=1)

    # --- Password recovery ---
    password_reset_expire_minutes: int = Field(default=20, ge=5, le=180)
    rate_limit_password_recovery_max: int = Field(default=5, ge=1)
    rate_limit_password_recovery_window_seconds: int = Field(default=3600, ge=1)
    email_provider: Literal["console", "smtp"] = "console"
    password_reset_url: str = "http://localhost:5173/reset-password?token={token}"
    email_from: str = "NovaChat <no-reply@localhost>"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # --- PDF ingestion ---
    max_upload_mb: int = Field(default=5, ge=1, le=50)
    max_pdf_pages: int = Field(default=200, ge=1)
    max_extracted_chars: int = Field(default=2_000_000, ge=1_000)
    max_documents_per_user: int = Field(default=50, ge=1)
    documents_enabled: bool = False
    upload_dir: Path = DEFAULT_UPLOAD_DIR  # only holds short-lived temp files
    chroma_dir: Path = DEFAULT_CHROMA_DIR
    chroma_collection: str = "novachat_chunks"
    chunk_size: int = Field(default=800, ge=100)
    chunk_overlap: int = Field(default=100, ge=0)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = Field(default=32, ge=1)
    embedding_preload: bool = True  # load the model in a background thread at startup
    rate_limit_upload_max: int = Field(default=10, ge=1)
    rate_limit_upload_window_seconds: int = Field(default=3600, ge=1)

    # --- LLM (local providers or a hosted OpenAI-compatible provider) ---
    llm_provider: Literal["ollama", "openai_compatible", "groq", "none"] = "ollama"
    llm_base_url: str = ""  # empty = default for the provider (see _validate_llm)
    llm_model: str = ""
    llm_api_key: SecretStr | None = Field(default=None, repr=False)
    llm_timeout_seconds: int = Field(default=180, ge=5, le=900)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    llm_max_tokens: int = Field(default=512, ge=16, le=4096)  # cap on the ANSWER length
    llm_num_ctx: int = Field(default=4096, ge=1024, le=32768)  # must match the server's context size

    # --- RAG ---
    rag_top_k: int = Field(default=4, ge=1, le=10)
    rag_max_distance: float = Field(default=0.65, gt=0.0, le=2.0)  # cosine distance; lower = stricter
    rag_max_context_chars: int = Field(default=4000, ge=500, le=20000)
    max_question_chars: int = Field(default=1000, ge=50, le=4000)
    rag_history_turns: int = Field(default=3, ge=0, le=10)  # previous Q&A pairs used for follow-ups; 0 = off
    max_chats_per_user: int = Field(default=100, ge=1)
    max_messages_per_chat: int = Field(default=200, ge=2)  # one Q&A = 2 messages
    rate_limit_chat_max: int = Field(default=20, ge=1)
    rate_limit_chat_window_seconds: int = Field(default=60, ge=1)

    _ephemeral_secret: bool = PrivateAttr(default=False)

    @model_validator(mode="after")
    def _validate_chunking(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self

    @model_validator(mode="after")
    def _validate_llm(self) -> "Settings":
        if self.llm_num_ctx - self.llm_max_tokens < 1024:
            raise ValueError("LLM_NUM_CTX must be at least 1024 larger than LLM_MAX_TOKENS")
        defaults = {
            "ollama": ("http://localhost:11434", "llama3.2:3b"),
            "openai_compatible": ("http://127.0.0.1:8080/v1", "local"),
            "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
            "none": ("", ""),
        }
        default_url, default_model = defaults[self.llm_provider]
        self.llm_base_url = (self.llm_base_url or default_url).rstrip("/")
        self.llm_model = self.llm_model or default_model
        if self.llm_provider == "groq" and (
            self.llm_api_key is None or not self.llm_api_key.get_secret_value().strip()
        ):
            raise ValueError("LLM_API_KEY is required when LLM_PROVIDER=groq")
        if self.llm_provider != "none" and not self.llm_base_url.startswith(("http://", "https://")):
            raise ValueError("LLM_BASE_URL must start with http:// or https://")
        return self

    @model_validator(mode="after")
    def _validate_auth_settings(self) -> "Settings":
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")

        if self.jwt_secret_key and len(self.jwt_secret_key) < MIN_SECRET_LENGTH:
            raise ValueError(f"JWT_SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters")

        if self.environment == "production":
            if not self.jwt_secret_key:
                raise ValueError("JWT_SECRET_KEY is required in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if self.bcrypt_rounds < 12:
                raise ValueError("BCRYPT_ROUNDS must be >= 12 in production")
        elif not self.jwt_secret_key:
            # Dev/test convenience: random per-process key. Safe, but tokens die on restart.
            self.jwt_secret_key = secrets.token_urlsafe(64)
            self._ephemeral_secret = True
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def temp_upload_dir(self) -> Path:
        return self.upload_dir / "tmp"

    @property
    def uses_ephemeral_secret(self) -> bool:
        return self._ephemeral_secret

    @property
    def refresh_cookie_path(self) -> str:
        """Cookie is only sent to the auth endpoints, never to chat/document routes."""
        return f"{self.api_prefix}/auth"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (parsed once per process)."""
    return Settings()
