import os
from pydantic import BaseModel

class Settings(BaseModel):
    port: int = int(os.getenv("PORT", "3000"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/asha_bol.db")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)

settings = Settings()
