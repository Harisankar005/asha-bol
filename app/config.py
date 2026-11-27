import os
from pydantic import BaseModel

class Settings(BaseModel):
    port: int = int(os.getenv("PORT", "3000"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/asha_bol.db")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    admin_token: str = os.getenv("ADMIN_TOKEN", "").strip()
    demo_mode: bool = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)

settings = Settings()
