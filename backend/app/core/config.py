import os
import secrets
import logging
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("pricehound.config")

INSECURE_DEFAULT_SECRET_KEYS = {
    "pricehound_gen5_insecure_development_secret_key_change_in_production",
    "change_me_in_production",
    "secret",
    "password",
    "123456",
}


class Settings(BaseSettings):
    PROJECT_NAME: str = "PriceHound Gen 6"
    VERSION: str = "6.0.0"
    API_V1_PREFIX: str = "/api/v1"
    
    # Environment & Database
    ENVIRONMENT: str = os.getenv("PRICEHOUND_ENV", "development").lower()
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite+aiosqlite:///{os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'pricehound.db').replace(chr(92), '/')}"
    )
    REDIS_URL: str = os.getenv("REDIS_URL", "")

    
    # Security & JWT
    SECRET_KEY: str = os.getenv("SECRET_KEY", "pricehound_gen5_insecure_development_secret_key_change_in_production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # Proxy & Scraping Config
    CUSTOM_PROXIES: str = os.getenv("PRICEHOUND_CUSTOM_PROXIES", "")
    ENABLE_BROWSER_FALLBACK: bool = True
    MAX_SCRAPE_TIMEOUT_SECONDS: float = 35.0
    MANAGED_SCRAPER_API_KEY: str = os.getenv("MANAGED_SCRAPER_API_KEY", "")
    MANAGED_SCRAPER_PROVIDER: str = os.getenv("MANAGED_SCRAPER_PROVIDER", "auto")
    DEFAULT_DOMAIN_DELAY_MS: int = 1500
    NOPECHA_API_KEY: str = os.getenv("NOPECHA_API_KEY", "")
    NOPECHA_EXTENSION_PATH: str = os.getenv("NOPECHA_EXTENSION_PATH", "")
    CAPTCHA_SOLVER_SIDECAR_URL: str = os.getenv("CAPTCHA_SOLVER_SIDECAR_URL", "")
    REMOTE_BROWSER_WS_URL: str = os.getenv("REMOTE_BROWSER_WS_URL", "")





    
    # Email / Alerting
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    EMAIL_FROM: str = os.getenv("EMAIL_FROM", "alerts@pricehound.local")
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    # CORS Config
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    def model_post_init(self, __context):
        self.validate_security()

    def validate_security(self):
        is_insecure = not self.SECRET_KEY or self.SECRET_KEY in INSECURE_DEFAULT_SECRET_KEYS
        is_prod = self.ENVIRONMENT in ("production", "prod", "staging")

        if is_prod and is_insecure:
            raise RuntimeError("CRITICAL SECURITY ERROR: Production deployment requires a secure, non-default SECRET_KEY.")
        elif is_insecure:
            ephemeral_key = secrets.token_hex(32)
            object.__setattr__(self, "SECRET_KEY", ephemeral_key)
            logger.warning(
                "INSECURE SECRET_KEY DETECTED: Generated secure ephemeral runtime SECRET_KEY for development session."
            )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )



@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
