import logging
import os
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class Settings(BaseModel):
    port: int = int(os.getenv("PORT", "3000"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/asha_bol.db")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    admin_token: str = os.getenv("ADMIN_TOKEN", "").strip()
    demo_mode: bool = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")
    app_timezone: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata"
    rate_limit_per_minute: int = max(1, int(os.getenv("RATE_LIMIT_PER_MINUTE", "30")))
    trust_proxy_headers: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() in ("true", "1", "yes")

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)


settings = Settings()


def get_app_tz() -> ZoneInfo:
    """Returns configured ZoneInfo timezone, falling back to Asia/Kolkata with a warning."""
    try:
        return ZoneInfo(settings.app_timezone)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        logger.warning(
            "Invalid APP_TIMEZONE '%s'; falling back to Asia/Kolkata",
            settings.app_timezone,
        )
        return ZoneInfo("Asia/Kolkata")


def get_app_now(reference_utc: datetime | None = None) -> datetime:
    """Returns current or reference datetime converted to the configured app timezone."""
    tz = get_app_tz()
    dt = reference_utc if reference_utc is not None else datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(tz)


def get_app_today_str(reference_utc: datetime | None = None) -> str:
    """Returns today's YYYY-MM-DD date string in the configured app timezone (default Asia/Kolkata)."""
    return get_app_now(reference_utc).strftime("%Y-%m-%d")
