import os
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo
from pydantic import BaseModel

class Settings(BaseModel):
    port: int = int(os.getenv("PORT", "3000"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/asha_bol.db")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    admin_token: str = os.getenv("ADMIN_TOKEN", "").strip()
    demo_mode: bool = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")
    app_timezone: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata"

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)

settings = Settings()

def get_app_tz() -> ZoneInfo:
    """Returns configured ZoneInfo timezone, defaulting safely to Asia/Kolkata."""
    try:
        return ZoneInfo(settings.app_timezone)
    except Exception:
        return ZoneInfo("Asia/Kolkata")

def get_app_now(reference_utc: Optional[datetime] = None) -> datetime:
    """Returns current or reference datetime converted to the configured app timezone."""
    tz = get_app_tz()
    dt = reference_utc if reference_utc is not None else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)

def get_app_today_str(reference_utc: Optional[datetime] = None) -> str:
    """Returns today's YYYY-MM-DD date string in the configured app timezone (default Asia/Kolkata)."""
    return get_app_now(reference_utc).strftime("%Y-%m-%d")
