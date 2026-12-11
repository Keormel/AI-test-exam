"""Application settings, read from environment variables (and an optional backend/.env file)."""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str) -> str:
    """Environment value, where an empty string counts as unset (as in a copied .env.example)."""
    return os.getenv(name) or default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        data_dir = BASE_DIR / "data"
        data_dir.mkdir(exist_ok=True)
        self.database_url: str = _env("DATABASE_URL", f"sqlite:///{(data_dir / 'relevo.db').as_posix()}")

        secret = _env("SECRET_KEY", "")
        self.secret_key_is_default = not secret
        # Without a configured key, tokens are signed with a per-process random key,
        # which means sessions do not survive a backend restart. Fine for a demo.
        self.secret_key: str = secret or secrets.token_hex(32)
        self.token_ttl_hours: int = int(_env("TOKEN_TTL_HOURS", "12"))

        # AI: "auto" uses the live model when an API key or auth token is present,
        # "live" always calls the API (credentials resolved by the Anthropic SDK),
        # "demo" never calls the API and uses clearly labelled simulated output.
        self.ai_mode_setting: str = _env("AI_MODE", "auto").strip().lower()
        self.ai_model: str = _env("AI_MODEL", "claude-opus-5-5")
        self.ai_effort: str = _env("AI_EFFORT", "low")
        self.ai_timeout_seconds: float = float(_env("AI_TIMEOUT_SECONDS", "60"))

        self.demo_mode: bool = _bool("DEMO_MODE", True)
        self.cors_origins: list[str] = [
            o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
        ]
        self.frontend_dist: Path = Path(_env("FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist")))

    @property
    def ai_live(self) -> bool:
        if self.ai_mode_setting == "demo":
            return False
        if self.ai_mode_setting == "live":
            return True
        return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


settings = Settings()
