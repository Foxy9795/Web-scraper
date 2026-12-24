import logging
import os
import secrets
from pathlib import Path
from typing import Any
from functools import lru_cache
from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("pricehound.config")

BACKEND_ROOT = Path(__file__).resolve().parents[2]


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


def _default_data_dir() -> str:
    return os.getenv("PRICEHOUND_DATA_DIR") or str(BACKEND_ROOT / "data")


def _default_database_url() -> str:
    db_path = BACKEND_ROOT / "pricehound.db"
    return f"sqlite+aiosqlite:///{db_path.as_posix()}"


def _load_or_create_dev_secret(data_dir: str) -> str:
    """
    Development-only SECRET_KEY: generated once per install and persisted under the data dir
    so JWTs survive restarts, instead of every install sharing one public, hardcoded key.
    """
    key_file = Path(data_dir) / ".dev_secret_key"
    try:
        if key_file.exists():
            existing = key_file.read_text(encoding="utf-8").strip()
            if len(existing) >= 32:
                return existing
        key_file.parent.mkdir(parents=True, exist_ok=True)
        fresh = secrets.token_hex(32)
        key_file.write_text(fresh, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return fresh
    except OSError as exc:
        logger.warning(f"Could not persist development SECRET_KEY ({exc}); using an ephemeral key for this process.")
        return secrets.token_hex(32)


class Settings(BaseSettings):
    PROJECT_NAME: str = "PriceHound Gen 6"
    VERSION: str = "6.0.0"
    API_V1_PREFIX: str = "/api/v1"

    # Environment & Database.
    # NOTE: `.env` values are only visible to pydantic-settings, never to os.getenv(), so every
    # PRICEHOUND_* name documented in .env.example is declared as an alias on its field.
    ENVIRONMENT: str = Field(
        default="development",
        validation_alias=AliasChoices("PRICEHOUND_ENV", "ENVIRONMENT"),
    )
    DATABASE_URL: str = Field(default_factory=_default_database_url)
    REDIS_URL: str = ""

    # Writable runtime state (image cache, session vault, learned strategies, browser profiles,
    # integration settings) lives here, outside the source tree, and is git-ignored.
    DATA_DIR: str = Field(
        default_factory=_default_data_dir,
        validation_alias=AliasChoices("PRICEHOUND_DATA_DIR", "DATA_DIR"),
    )

    # Security & JWT
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Self-service sign-up. The first account becomes the administrator, so on a public server register your own
    # account right after deploying and then set ALLOW_REGISTRATION=false.
    ALLOW_REGISTRATION: bool = True

    # Unauthenticated "guest" sessions (local single-user convenience). Always disabled in production.
    ALLOW_GUEST_ACCESS: bool = Field(
        default=True,
        validation_alias=AliasChoices("PRICEHOUND_ALLOW_GUEST", "ALLOW_GUEST_ACCESS"),
    )

    # Proxy & Scraping Config
    CUSTOM_PROXIES: str = Field(
        default="",
        validation_alias=AliasChoices("PRICEHOUND_CUSTOM_PROXIES", "CUSTOM_PROXIES"),
    )
    ENABLE_FREE_PROXIES: bool = Field(
        default=False,
        validation_alias=AliasChoices("PRICEHOUND_ENABLE_FREE_PROXIES", "ENABLE_FREE_PROXIES"),
        description="Enables automated free rotating public proxy pool fallback for geo-restricted/walled stores."
    )
    # Walled stores answer a headless browser with a challenge page but often serve a real, windowed Chrome: with this on, the zendriver tier launches the
    # installed Google Chrome with a visible window placed off-screen (needs a display: Windows, macOS, or Linux with DISPLAY/Xvfb). Turn it off on a server without one.
    # Headless browser/fetch tools tried on walled stores, in this order (comma list; empty = scraper/browser_tools.DEFAULT_ORDER, the measured order).
    # camoufox / zendriver / playwright are the cascade's own browser layers and can be placed among the tools.
    BROWSER_TOOL_ORDER: str = ""
    ENABLE_BROWSER_TOOLS: bool = True   # the registry tier at all (L4T); the cascade's own browser layers are controlled by ENABLE_BROWSER_FALLBACK
    # One scrape never spends more than this many seconds in the tool tier, and stops after this many tools returned a real page with no price in it
    # (a page that rendered fine and states no price will not gain one from a seventh tool).
    BROWSER_TOOL_BUDGET_SECONDS: int = 40
    # Browser tiers raced at once on one page (the first that reads a price wins, the rest are stopped). 1 = one browser at a time: from a single address, three
    # different fingerprints within seconds look like a bot, and a measured run was WORSE with 3 than with 1. Raise it only on an address with a good reputation.
    BROWSER_TOOL_PARALLEL: int = 1
    # A store that walled a plain HTTP client is not asked again by the plain HTTP tiers for this many hours (each refusal is one more bot signal against us): its next scrape goes
    # straight to the browser tier. 0 turns this off.
    WALL_MEMORY_HOURS: float = 6.0
    BROWSER_TOOL_TIMEOUT: int = 120       # one participant's limit, in seconds
    # A store is not shown three browsers at the same instant (that is what gets an address blocked): the next participant starts only when the previous
    # ones have not answered within this many seconds.
    BROWSER_TOOL_STAGGER_SECONDS: float = 8.0
    # After a tier in which every participant got a challenge page, the same store is not tried again for this long (seconds).
    BROWSER_WALL_COOLDOWN_SECONDS: int = 1200
    BROWSER_MAX_CONCURRENT: int = 2       # browsers alive at once across ALL concurrent scrapes (each runs headless, 300-500 MB each; was 6 and filled a 16 GB machine)
    BROWSER_TOOL_MAX_NO_PRICE: int = 2
    # http://host:port (or ws://) of an already-running Chromium-compatible browser with remote debugging (Rayobrowse, Lightpanda, Browserless, CloakBrowser...).
    # Scout attaches to it instead of launching Chrome. Empty = launch the local Chrome.
    REMOTE_CDP_URL: str = ""
    # Interpreter of the isolated virtualenv that holds Scrapling, Crawl4AI, Crawlee, VoidCrawl, Brimp and wreq (scraper/sidecar.py). Empty = ~/phtools.
    TOOLS_PYTHON: str = Field(default="", validation_alias=AliasChoices("PRICEHOUND_TOOLS_PYTHON", "TOOLS_PYTHON"))
    # Folder holding the standalone binaries (moli, katana, gospider), see scraper/binary_tools.py. Empty = ~/phtools_bin.
    TOOLS_BIN_DIR: str = Field(default="", validation_alias=AliasChoices("PRICEHOUND_TOOLS_BIN", "TOOLS_BIN_DIR"))
    BROWSER_HEADED: bool = False   # off by default: headless only, so a scrape does not open windows or cost extra compute
    MIN_FREE_MEMORY_MB: int = 500   # no new headless browser is started below this much free memory (0 = never block); see scraper/memory_guard.py
    ENABLE_BROWSER_FALLBACK: bool = True   # browser layers L4A/L4B; each is skipped (one warning) if its browser is not installed, see scraper/browser_setup.py
    # Live feed of scrape outcomes to the local Terminal "Scraper Warfare Monitor" (services/telemetry_stream.py). 0 = off.
    # Loopback only: the monitor listens on 127.0.0.1:9876 by default.
    WARFARE_MONITOR_PORT: int = 0
    # Google Gemini (AI dossier, smart search, price verifier). Available whenever a key is set, but it is only ever CALLED on an explicit user action
    # (the "Ask Gemini" button, a smart-search query): nothing is sent to Google while a page is merely viewed. Calls are cached and capped per day.
    # A small language model running on THIS computer through Ollama (https://ollama.com). The deal check prefers it over Gemini: free, private (nothing leaves the PC), no daily cap.
    # Like Gemini it only writes words around the verified figures it is handed, is only called when the person asks, and its answer is thrown away if it quotes a figure that is not in
    # the data (ai_studio.ground_ai_result). Install: `ollama pull qwen2.5:3b`. Off when ENABLE_LOCAL_SLM is false or Ollama is not running (the built-in rules answer).
    ENABLE_LOCAL_SLM: bool = True
    OLLAMA_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    ENABLE_GEMINI: bool = True
    GEMINI_API_KEY: str = ""
    # A cheap flash-lite model (low cost per call; the lite tier has the most generous daily allowance). Verified to answer for the owner's key; gemini-2.5-flash-lite is listed but returns 404.
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_DAILY_CALL_LIMIT: int = 40
    GEMINI_CACHE_HOURS: int = 24
    # First-party store APIs (scraper/official_api_resolvers.py): the stores' own product-data endpoints, called the way their web pages call them.
    ENABLE_OFFICIAL_API_RESOLVERS: bool = True
    # Target's web client key. It is public (every target.com page ships it) and only identifies the web client; override if Target rotates it.
    TARGET_REDSKY_KEY: str = "9f36aeafbe60771e321a7cc95a78140772ab3e96"
    # Privacy switch: when False, product URLs are never forwarded to third-party "reader" services
    # (r.jina.ai) or public search engines as a last-resort extraction fallback.
    # Opt-in: let Gemini confirm/reject a doubtful extracted price (scraper/price_verifier.py). Sends a page-text excerpt to Google.
    # Last resort for a page that loaded but whose price no extractor found: Gemini points at the price and the code verifies the quote (scraper/gemini_reader.py).
    # Off by default: it sends an excerpt of the product page to Google, and spends from the same capped daily Gemini budget.
    ENABLE_GEMINI_READER: bool = False
    ENABLE_LLM_PRICE_VERIFY: bool = False
    ALLOW_THIRD_PARTY_READERS: bool = False  # opt-in: forwards product URLs to r.jina.ai (reader) when a store blocks us (off unless the owner turns it on)
    MAX_SCRAPE_TIMEOUT_SECONDS: float = 35.0
    # Honour robots.txt (Disallow rules and Crawl-delay) before scraping a URL. Off by default: it is a policy choice, and Python's
    # robots parser does not understand the '*' / '$' wildcard extensions, so enabling it can over- or under-block some stores.
    ENFORCE_ROBOTS_TXT: bool = False
    # Optional discovery source (services/search_discovery.py), OFF by default: candidate store URLs from a public search results page fetched with an ordinary
    # HTTP client, robots.txt obeyed, rate limited. Candidates are only leads: each must pass the usual identity verification before it is stored.
    ENABLE_SEARCH_DISCOVERY: bool = False
    SEARCH_DISCOVERY_URL_TEMPLATE: str = "https://html.duckduckgo.com/html/?q={q}"
    SEARCH_DISCOVERY_MIN_INTERVAL_SECONDS: float = 8.0
    # Scheduled backup of the product archive (DATA_DIR/products) to DATA_DIR/backups/*.zip, newest N kept (services/archive_backup.py).
    ENABLE_ARCHIVE_BACKUP: bool = True
    ARCHIVE_BACKUP_KEEP: int = 7
    ARCHIVE_BACKUP_INTERVAL_HOURS: int = 24
    # Identical scrapes within this window (extension + gateway + discovery hitting the same URL) reuse one result. The scheduler and the
    # rescrape button bypass it. 0 disables the cache.
    CACHE_TTL_SECONDS: int = 120
    MANAGED_SCRAPER_API_KEY: str = ""
    MANAGED_SCRAPER_PROVIDER: str = "auto"
    DEFAULT_DOMAIN_DELAY_MS: int = 1500
    NOPECHA_API_KEY: str = ""
    NOPECHA_EXTENSION_PATH: str = ""
    CAPTCHA_SOLVER_SIDECAR_URL: str = ""
    ENABLE_CAPTCHA_SOLVING: bool = Field(
        default=True,
        validation_alias=AliasChoices("ENABLE_CAPTCHA_SOLVING", "PRICEHOUND_ENABLE_CAPTCHA_SOLVING"),
        description="Master switch for in-browser automated CAPTCHA and challenge solving"
    )
    REMOTE_BROWSER_WS_URL: str = ""

    # Email / Alerting
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "alerts@pricehound.local"
    TELEGRAM_BOT_TOKEN: str = ""
    # Value passed to Telegram's setWebhook(secret_token=...). Telegram echoes it in the
    # X-Telegram-Bot-Api-Secret-Token header, which is how we know a request really came from Telegram.
    TELEGRAM_WEBHOOK_SECRET: str = ""

    # Where the owner's web app (dashboard) runs; the extension's "Open dashboard" link is built from this on the server.
    FRONTEND_URL: str = Field(
        default="http://localhost:3010",
        validation_alias=AliasChoices("PRICEHOUND_FRONTEND_URL", "FRONTEND_URL"),
    )

    # Host header allow-list (DNS-rebinding guard): the local API answers only to its own loopback names unless more are listed here (comma separated, e.g. for Docker).
    ALLOWED_HOSTS_EXTRA: str = Field(default="", validation_alias=AliasChoices("PRICEHOUND_ALLOWED_HOSTS", "ALLOWED_HOSTS_EXTRA"))

    # CORS Config
    ALLOWED_ORIGINS: list[str] | str = [
        "http://localhost:2000",
        "http://127.0.0.1:2000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:3010",
        "http://127.0.0.1:3010",
        "http://localhost:7000",
        "http://127.0.0.1:7000",
        "http://localhost:8010",
        "http://127.0.0.1:8010",
    ]

    @field_validator("ENVIRONMENT", mode="after")
    @classmethod
    def normalize_environment(cls, v: str) -> str:
        return (v or "development").strip().lower()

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
                    logger.debug("config.assemble_cors_origins: ignored error", exc_info=True)
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        elif isinstance(v, (list, tuple)):
            return [str(origin).strip() for origin in v if str(origin).strip()]
        return [
            "http://localhost:3010",
            "http://127.0.0.1:3010",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            "http://localhost:8010",
            "http://127.0.0.1:8010",
        ]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def guest_access_enabled(self) -> bool:
        """Guest sessions are a local-development convenience and can never be on in production."""
        return bool(self.ALLOW_GUEST_ACCESS) and not self.is_production

    def data_path(self, *parts: str) -> str:
        """Absolute path inside the runtime data directory (parent folders are created on demand)."""
        base = Path(self.DATA_DIR).resolve()
        for part in parts:
            if Path(part).is_absolute():
                raise ValueError(f"Absolute path not permitted in data_path: {part!r}")
        path = base.joinpath(*parts).resolve()
        if path != base and base not in path.parents:
            raise ValueError(f"Path traversal outside DATA_DIR is not permitted: {parts!r}")
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path)

    def data_file(self, name: str, legacy_path: str = "") -> str:
        """
        Path of a runtime-state file inside the data dir. If the file only exists at its old in-source-tree
        location (older builds wrote state next to the code), it is copied over once so nothing is lost.
        """
        target = self.data_path(name)
        try:
            if legacy_path and not os.path.exists(target) and os.path.exists(legacy_path):
                import shutil
                shutil.copy2(legacy_path, target)
        except OSError as exc:
            logger.warning(f"Could not migrate legacy state file {legacy_path}: {exc}")
        return target

    def validate_security(self):
        if self.is_production:
            key = (self.SECRET_KEY or "").strip()
            if not key:
                raise RuntimeError("CRITICAL SECURITY ERROR: Production deployment requires a non-empty SECRET_KEY.")
            if key in INSECURE_DEFAULT_SECRET_KEYS or any(sub in key.lower() for sub in INSECURE_SUBSTRINGS):
                raise RuntimeError(
                    "CRITICAL SECURITY ERROR: Production deployment is using a known insecure default or placeholder SECRET_KEY. "
                    "Generate a strong, random key using `openssl rand -hex 32`."
                )
            if len(key) < 32:
                raise RuntimeError(
                    f"CRITICAL SECURITY ERROR: Production SECRET_KEY is too short ({len(key)} chars). "
                    f"Must be at least 32 characters long."
                )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not (s.SECRET_KEY or "").strip() and not s.is_production:
        s.SECRET_KEY = _load_or_create_dev_secret(s.DATA_DIR)
    return s


settings = get_settings()
