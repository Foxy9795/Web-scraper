import os
from typing import Any
from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


INSECURE_DEFAULT_SECRET_KEYS = {
    "pricehound_gen5_insecure_development_secret_key_change_in_production",
    "pricehound_production_secret_key_change_me_987654321",
    "pricehound_gen6_secret_key_change_in_production_987654321",
    "your_random_secret_key_here_min_32_chars",
    "replace_with_a_secure_random_hex_token_min_32_chars",
    "secret", "changeme", "change_me", "password", "admin", "12345678",
    "pricehound_secret_key", "default_secret_key", "insecure_secret_key",
}

INSECURE_SUBSTRINGS = ["change_me", "changeme", "insecure", "default_secret", "replace_with"]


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
    ENABLE_BROWSER_FALLBACK: bool = os.getenv("ENABLE_BROWSER_FALLBACK", "false").lower() in ("true", "1", "yes")
    MAX_SCRAPE_TIMEOUT_SECONDS: float = 35.0
    ENFORCE_ROBOTS_TXT: bool = False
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
    ALLOWED_ORIGINS: list[str] | str = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                try:
                    import json
                    parsed = json.loads(v)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except Exception:
                    pass
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        elif isinstance(v, (list, tuple)):
            return [str(origin).strip() for origin in v if str(origin).strip()]
        return [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]

    def validate_security(self):
        if self.ENVIRONMENT == "production":
            key = (self.SECRET_KEY or "").strip()
            if not key:
                raise RuntimeError("CRITICAL SECURITY ERROR: Production deployment requires a non-empty SECRET_KEY.")
            if key in INSECURE_DEFAULT_SECRET_KEYS or any(sub in key.lower() for sub in INSECURE_SUBSTRINGS):
                raise RuntimeError(
                    f"CRITICAL SECURITY ERROR: Production deployment is using a known insecure default or placeholder SECRET_KEY. "
                    f"Generate a strong, random key using `openssl rand -hex 32`."
                )
            if len(key) < 32:
                raise RuntimeError(
                    f"CRITICAL SECURITY ERROR: Production SECRET_KEY is too short ({len(key)} chars). "
                    f"Must be at least 32 characters long."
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
