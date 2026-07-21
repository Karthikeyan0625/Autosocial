# ═══════════════════════════════════════════════════════════════
# backend/config.py — Environment configuration
# ═══════════════════════════════════════════════════════════════
import os

from pydantic_settings import BaseSettings
from typing import List
from urllib.parse import quote_plus

CLOUDINARY_CLOUD_NAME: str = os.getenv("CLOUDINARY_CLOUD_NAME")
CLOUDINARY_API_KEY: str = os.getenv("CLOUDINARY_API_KEY")
CLOUDINARY_API_SECRET: str = os.getenv("CLOUDINARY_API_SECRET")


class Settings(BaseSettings):
    # App
    APP_NAME: str = "AutoSocial AI"
    APP_BASE_URL: str = "http://localhost:8000"          # FIX: was missing — used in social_accounts.py
    SECRET_KEY: str = "change_me_in_env"                 # FIX: must be overridden in .env, never hardcode
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24           # 24 hours
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Internal / Service-to-service
    INTERNAL_API_KEY: str = "change_me_internal_key"     # Override in .env

    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET")

    # Database
    DATABASE_URL: str = "mysql+pymysql://root:Keerthi06#@localhost:3306/autosocial_ai"
    DB_USER: str = "root"
    DB_PASSWORD: str = "Keerthi06#"
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str = "autosocial_ai"
    DB_CHARSET: str = "utf8mb4"

    # OpenAI
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY")
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY")
    # Twilio SMS

    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER: str = os.getenv("TWILIO_PHONE_NUMBER")

    # ── Social Platform OAuth Credentials ─────────────────────
    # FIX: all of these were missing but referenced via getattr() in social_accounts.py
    INSTAGRAM_CLIENT_ID: str = os.getenv("INSTAGRAM_CLIENT_ID")
    INSTAGRAM_CLIENT_SECRET: str = os.getenv("INSTAGRAM_CLIENT_SECRET")
    FACEBOOK_APP_ID: str = os.getenv("FACEBOOK_APP_ID")
    FACEBOOK_APP_SECRET: str = os.getenv("FACEBOOK_APP_SECRET")
    LINKEDIN_CLIENT_ID: str = os.getenv("LINKEDIN_CLIENT_ID")
    LINKEDIN_CLIENT_SECRET: str = os.getenv("LINKEDIN_CLIENT_SECRET")
    TWITTER_CLIENT_ID: str = os.getenv("TWITTER_CLIENT_ID")
    TWITTER_CLIENT_SECRET: str = os.getenv("TWITTER_CLIENT_SECRET")

    # Legacy direct-token fields (kept for backwards compat)
    INSTAGRAM_ACCESS_TOKEN: str = ""
    FACEBOOK_ACCESS_TOKEN: str = ""
    LINKEDIN_ACCESS_TOKEN: str = ""
    TWITTER_API_KEY: str = ""
    TWITTER_API_SECRET: str = ""
    TWITTER_ACCESS_TOKEN: str = ""
    TWITTER_ACCESS_SECRET: str = ""

    # n8n Webhook
    N8N_WEBHOOK_URL: str = "http://localhost:5678/webhook"
    N8N_API_KEY: str = ""

    # File Upload
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8080"]

    model_config = {
    "env_file": ".env",
    "env_file_encoding": "utf-8",
    "extra": "ignore"
}

    @property
    def database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        password = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{self.DB_USER}:{password}@{self.DB_HOST}:"
            f"{self.DB_PORT}/{self.DB_NAME}?charset={self.DB_CHARSET}"
        )


settings = Settings()
print("DATABASE_URL =", settings.DATABASE_URL)
