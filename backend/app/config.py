"""Application configuration, loaded from environment variables / .env."""
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"), extra="ignore", env_ignore_empty=True
    )

    # Core
    environment: str = "development"  # development | production
    secret_key: str = "dev-only-change-me-dev-only-change-me"
    database_url: str = f"sqlite:///{BASE_DIR / 'goldseller.db'}"
    timezone: str = "Africa/Lagos"
    public_base_url: str = "http://localhost:8000"  # where Telegram reaches the API
    admin_base_url: str = "http://localhost:3000"  # Next.js admin site, used in links
    cors_origins: str = "http://localhost:3000"
    # Keep-awake: free hosts (Render free) sleep after 15 min without visitors. The backend then
    # visits its own public /api/health every few minutes. Auto-on when running on Render.
    keep_awake: bool | None = None
    keep_awake_minutes: int = 10

    # Telegram
    telegram_bot_token: str = ""
    telegram_mode: str = "webhook"  # webhook | polling | off
    telegram_webhook_secret: str = ""
    owner_telegram_chat_id: int | None = None

    # AI provider: "anthropic" (direct), "openrouter" (Claude via OpenRouter) or "groq" (free open models)
    llm_provider: str = "anthropic"
    groq_api_key: str = ""
    # Tried in order: each Groq model has its own free daily quota. OpenRouter (if its key is set) is the last resort.
    groq_models: str = "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"
    groq_max_tokens: int = 1024  # reply budget; Groq's free tier counts it toward 8,000 tokens/min per model
    openrouter_api_key: str = ""
    openrouter_model: str = "anthropic/claude-sonnet-5.5"
    openrouter_base_url: str = "https://openrouter.ai/api"  # Anthropic-compatible endpoint (no /v1)

    # Claude
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"
    claude_effort: str = "low"
    claude_fallbacks: bool = True
    claude_max_tool_rounds: int = 8
    claude_max_tokens: int = 4000  # reply budget incl. thinking; OpenRouter reserves credit for this up front
    claude_rate_limit_per_minute: int = 8

    # Storage
    storage_backend: str = "local"  # local | supabase | s3 | cloudinary
    supabase_url: str = ""  # https://<project>.supabase.co
    supabase_secret_key: str = ""  # Project Settings → API Keys → secret (sb_secret_…) or service_role
    supabase_bucket: str = "media"  # public bucket, created automatically
    media_dir: str = str(BASE_DIR / "media")
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_public_base_url: str = ""
    cloudinary_url: str = ""

    # Email (optional, for password resets)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    # Voice notes (free, runs on this machine): faster-whisper hears, Kokoro speaks
    whisper_model: str = "base"  # tiny | base | small | medium — bigger is more accurate but slower
    voice_models_dir: str = str(BASE_DIR / "voice-models")

    # Backups
    backup_dir: str = str(BASE_DIR / "backups")
    backup_keep: int = 14

    @property
    def use_openrouter(self) -> bool:
        return self.llm_provider.strip().lower() == "openrouter"

    @property
    def use_groq(self) -> bool:
        return self.llm_provider.strip().lower() == "groq"

    @property
    def groq_model_list(self) -> list[str]:
        return [m.strip() for m in self.groq_models.split(",") if m.strip()]

    @property
    def ai_model(self) -> str:
        if self.use_groq:
            return self.groq_model_list[0] if self.groq_model_list else ""
        return self.openrouter_model if self.use_openrouter else self.claude_model

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _use_render_url(self):
        """On Render, a leftover localhost PUBLIC_BASE_URL (copied from a laptop .env) is replaced with
        the service's own https address, so the Telegram webhook and links still work."""
        import os

        render_url = os.environ.get("RENDER_EXTERNAL_URL", "")
        if render_url.startswith("https://") and any(h in self.public_base_url for h in ("localhost", "127.0.0.1")):
            self.public_base_url = render_url
        return self

    @property
    def keep_awake_url(self) -> str | None:
        """Public health URL to ping, or None when keep-awake is off / there's no public address."""
        import os

        on_render = bool(os.environ.get("RENDER"))
        if self.keep_awake is False or (self.keep_awake is None and not on_render):
            return None
        base = self.public_base_url
        if "localhost" in base or "127.0.0.1" in base:
            base = os.environ.get("RENDER_EXTERNAL_URL", "")
        return f"{base.rstrip('/')}/api/health" if base.startswith("http") else None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
