"""Application settings, read from environment variables (and an optional backend/.env file)."""

import os
import secrets
from contextvars import ContextVar
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
demo_context = ContextVar("relevo_demo", default=False)
seeding_context = ContextVar("relevo_seeding", default=False)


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
        data_dir = Path(_env("DATA_DIR", str(BASE_DIR / "data")))
        data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir
        self.demo_session_hours = 24
        self.demo_session_limit = int(_env("DEMO_SESSION_LIMIT", "40"))
        self.backup_enabled = _bool("BACKUP_ENABLED", True)
        self.database_url: str = _env("DATABASE_URL", f"sqlite:///{(data_dir / 'relevo.db').as_posix()}")

        secret = _env("SECRET_KEY", "")
        self.secret_key_is_default = not secret
        # Without a configured key, tokens are signed with a per-process random key,
        # which means sessions do not survive a backend restart. Fine for a demo.
        self.secret_key: str = secret or secrets.token_hex(32)
        self.token_ttl_hours: int = int(_env("TOKEN_TTL_HOURS", "12"))

        # auto: Gemini when GEMINI_API_KEY/GOOGLE_API_KEY is configured.
        # live: attempt Gemini; failures use a clearly labelled local fallback.
        # demo: never call an AI provider.
        self.ai_mode_setting: str = _env("AI_MODE", "auto").strip().lower()
        self.ai_model: str = _env("AI_MODEL", "gemini-flash-latest")
        self.ai_timeout_seconds: float = float(_env("AI_TIMEOUT_SECONDS", "60"))
        self.worker_enabled = _bool("AUTOMATION_WORKER_ENABLED", True)
        self.worker_interval = max(10, int(_env("AUTOMATION_INTERVAL_SECONDS", "30")))
        self.external_enabled = _bool("EXTERNAL_ACTIONS_ENABLED", False)
        self.smtp_host = _env("SMTP_HOST", "")
        self.smtp_port = int(_env("SMTP_PORT", "587"))
        self.smtp_user = _env("SMTP_USER", "")
        self.smtp_password = _env("SMTP_PASSWORD", "")
        self.smtp_from = _env("SMTP_FROM", "")
        self.smtp_tls = _bool("SMTP_STARTTLS", True)
        self.graph_tenant = _env("GRAPH_TENANT_ID", "")
        self.graph_client = _env("GRAPH_CLIENT_ID", "")
        self.graph_secret = _env("GRAPH_CLIENT_SECRET", "")
        self.graph_mailbox = _env("GRAPH_CALENDAR_MAILBOX", "")
        self.graph_domain = _env("GRAPH_USER_DOMAIN", "")
        self.graph_groups = _env("GRAPH_ACCESS_GROUPS_JSON", "{}")
        self.esign_url = _env("ESIGN_CONNECTOR_URL", "")
        self.esign_token = _env("ESIGN_CONNECTOR_TOKEN", "")
        self.esign_provider = _env("ESIGN_PROVIDER", "docusign")
        self.docusign_base = _env("DOCUSIGN_BASE_URL", "https://demo.docusign.net/restapi")
        self.docusign_account = _env("DOCUSIGN_ACCOUNT_ID", "")
        self.docusign_token = _env("DOCUSIGN_ACCESS_TOKEN", "")

        self.demo_mode: bool = _bool("DEMO_MODE", True)
        self.cors_origins: list[str] = [
            o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
        ]
        self.frontend_dist: Path = Path(_env("FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist")))

    @property
    def ai_live(self) -> bool:
        if demo_context.get() or seeding_context.get():
            return False
        if self.ai_mode_setting == "demo":
            return False
        if self.ai_mode_setting == "live":
            return True
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))


settings = Settings()
