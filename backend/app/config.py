from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All configuration sourced from environment variables.
    Required fields raise a clear ValidationError on startup if missing —
    the same pattern Inbox Zero uses with Zod, implemented via pydantic-settings.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    # Application
    APP_NAME: str = "InboxOS"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://inboxos:inboxos@localhost:5432/inboxos"

    # ----------------------------------------------------------------
    # Encryption — three-tier strategy (see architecture doc)
    # Tier 1: OAuth tokens       (highest sensitivity)
    # Tier 2: AI-generated summaries
    # Tier 3: Cached snippets
    # ----------------------------------------------------------------
    OAUTH_TOKEN_ENCRYPTION_KEY: SecretStr
    AI_SUMMARY_ENCRYPTION_KEY: SecretStr
    SNIPPET_ENCRYPTION_KEY: SecretStr

    # JWT (InboxOS sessions — independent of Google OAuth tokens)
    JWT_SECRET_KEY: SecretStr
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Google OAuth — optional for Outlook-only deployments.
    # The auth router returns HTTP 503 when these are missing.
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: SecretStr = SecretStr("")
    # HTTP cookies do not scope to ports (RFC 6265). The oauth_state cookie set
    # on localhost:3000 IS sent when Google redirects to localhost:8000, so the
    # callback goes directly to FastAPI without an extra proxy hop.
    # Register http://localhost:8000/api/v1/auth/callback in Google Cloud Console.
    # In production, set this to your real domain: https://yourdomain.com/api/v1/auth/callback
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/callback"

    # Override with http://localhost:4002 to use the local emulator
    GMAIL_API_BASE_URL: str = "https://www.googleapis.com"
    GOOGLE_OAUTH_BASE_URL: str = "https://accounts.google.com"
    # Token and revoke endpoints live on oauth2.googleapis.com, not accounts.google.com
    GOOGLE_TOKEN_URI: str = "https://oauth2.googleapis.com/token"
    GOOGLE_REVOKE_URI: str = "https://oauth2.googleapis.com/revoke"

    # Microsoft / Outlook OAuth
    OUTLOOK_CLIENT_ID: str = ""
    OUTLOOK_CLIENT_SECRET: SecretStr = SecretStr("")
    OUTLOOK_TENANT_ID: str = "common"
    OUTLOOK_REDIRECT_URI: str = "http://localhost:8000/auth/outlook/callback"
    MICROSOFT_TOKEN_URI: str = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
    MICROSOFT_AUTH_URL: str = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize"
    MICROSOFT_GRAPH_BASE_URL: str = "https://graph.microsoft.com/v1.0"

    @property
    def microsoft_token_uri(self) -> str:
        return self.MICROSOFT_TOKEN_URI.replace("{tenant}", self.OUTLOOK_TENANT_ID)

    @property
    def microsoft_auth_url(self) -> str:
        return self.MICROSOFT_AUTH_URL.replace("{tenant}", self.OUTLOOK_TENANT_ID)

    # CORS
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    # AI (Ollama — local LLM provider)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"

    # Worker
    WORKER_POLL_INTERVAL_SECONDS: float = 2.0
    WORKER_JOB_TIMEOUT_SECONDS: int = 3600

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith(("postgresql", "sqlite")):
            raise ValueError("DATABASE_URL must use postgresql or sqlite driver")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
