import logging
import json
import os
import time
from typing import Dict, Any, Optional
from curl_cffi.requests import AsyncSession

from app.core.config import settings
from app.scraper.browser_profiles import BrowserProfile, get_random_profile

logger = logging.getLogger("pricehound.session_manager")

# Local cache file for domain capabilities and cookies
STRATEGY_CACHE_PATH = settings.data_file(
    "domain_strategies.json",
    legacy_path=os.path.join(os.path.dirname(__file__), "..", "services", "domain_strategies.json"),
)


class SessionManager:
    """
    Manages persistent domain sessions, cookies, token bootstrapping,
    and adaptive transport strategy memory.
    """

    def __init__(self):
        self._domain_strategies: Dict[str, Dict[str, Any]] = {}
        self._cookie_jars: Dict[str, Dict[str, str]] = {}
        self._load_strategies()

    def _load_strategies(self):
        try:
            if os.path.exists(STRATEGY_CACHE_PATH):
                with open(STRATEGY_CACHE_PATH, "r", encoding="utf-8") as f:
                    self._domain_strategies = json.load(f)
        except Exception as e:
            logger.debug(f"Could not load domain strategies: {e}")

    def _save_strategies(self):
        try:
            os.makedirs(os.path.dirname(STRATEGY_CACHE_PATH), exist_ok=True)
            tmp = f"{STRATEGY_CACHE_PATH}.{os.getpid()}.tmp"   # write beside it, then replace: a crash mid-write must not leave a truncated memory file
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._domain_strategies, f, indent=2)
            os.replace(tmp, STRATEGY_CACHE_PATH)
        except Exception as e:
            logger.debug(f"Could not save domain strategies: {e}")

    def get_preferred_layer(self, domain: str) -> Optional[str]:
        domain_clean = domain.lower().removeprefix("www.")
        entry = self._domain_strategies.get(domain_clean)
        if entry:
            # Check if recent success
            if entry.get("success_count", 0) > 0:
                return entry.get("preferred_layer")
        return None

    def record_strategy_success(self, domain: str, layer: str, response_time_ms: int = 0):
        domain_clean = domain.lower().removeprefix("www.")
        if domain_clean not in self._domain_strategies:
            self._domain_strategies[domain_clean] = {
                "preferred_layer": layer,
                "success_count": 1,
                "failure_count": 0,
                "avg_response_ms": response_time_ms,
                "last_success": time.time(),
            }
        else:
            entry = self._domain_strategies[domain_clean]
            entry["preferred_layer"] = layer
            entry["failure_count"] = 0
            entry["success_count"] = entry.get("success_count", 0) + 1
            entry["last_success"] = time.time()
        self._save_strategies()

    def mark_walled(self, domain: str) -> None:
        """Remember that this store answered a plain HTTP client with a bot wall (a challenge / WAF block, not a rate limit)."""
        domain_clean = domain.lower().removeprefix("www.")
        entry = self._domain_strategies.setdefault(domain_clean, {"preferred_layer": None, "success_count": 0, "failure_count": 0, "avg_response_ms": 0})
        entry["walled_at"] = time.time()
        self._save_strategies()

    def recently_walled(self, domain: str, hours: float) -> bool:
        entry = self._domain_strategies.get(domain.lower().removeprefix("www."))
        return bool(entry and entry.get("walled_at") and time.time() - float(entry["walled_at"]) < hours * 3600)

    def clear_walled(self, domain: str) -> None:
        """A plain HTTP tier read the store again: the wall is gone."""
        entry = self._domain_strategies.get(domain.lower().removeprefix("www."))
        if entry and entry.pop("walled_at", None) is not None:
            self._save_strategies()

    def record_strategy_failure(self, domain: str, layer: str):
        domain_clean = domain.lower().removeprefix("www.")
        if domain_clean in self._domain_strategies:
            entry = self._domain_strategies[domain_clean]
            entry["failure_count"] = entry.get("failure_count", 0) + 1
            if entry.get("preferred_layer") == layer and entry["failure_count"] > 3:
                # Demote a repeatedly failing layer: forget it so the cascade starts from the cheap layers again. (It used to be
                # replaced by "L4_CAMOUFOX", a layer that is disabled unless ENABLE_BROWSER_FALLBACK is set.)
                entry["preferred_layer"] = None
                entry["failure_count"] = 0
            self._save_strategies()

    def store_cookies(self, domain: str, cookies: Dict[str, str]):
        domain_clean = domain.lower().removeprefix("www.")
        if domain_clean not in self._cookie_jars:
            self._cookie_jars[domain_clean] = {}
        self._cookie_jars[domain_clean].update(cookies)

    def set_cookie(self, domain: str, name: str, value: str):
        domain_clean = domain.lower().removeprefix("www.")
        if domain_clean not in self._cookie_jars:
            self._cookie_jars[domain_clean] = {}
        self._cookie_jars[domain_clean][name] = value

    def get_cookies(self, domain: str) -> Dict[str, str]:
        domain_clean = domain.lower().removeprefix("www.")
        return self._cookie_jars.get(domain_clean, {})


    async def bootstrap_session(self, domain: str, profile: Optional[BrowserProfile] = None) -> Dict[str, str]:
        """
        Visits the domain root homepage to warm up cookies, session tokens,
        and consent state before requesting targeted product pages.
        """
        profile = profile or get_random_profile()
        domain_clean = domain.lower().removeprefix("www.")
        root_url = f"https://www.{domain_clean}/"

        try:
            headers = profile.get_headers()
            async with AsyncSession(impersonate=profile.impersonate_target) as session:
                resp = await session.get(root_url, headers=headers, timeout=10)
                if resp.cookies:
                    cookie_dict = dict(resp.cookies)
                    self.store_cookies(domain, cookie_dict)
                    logger.info(f"Successfully bootstrapped {len(cookie_dict)} cookies for domain {domain}")
                    return cookie_dict
        except Exception as e:
            logger.debug(f"Bootstrap warm-up failed for {domain}: {e}")
        return self.get_cookies(domain)


session_manager = SessionManager()
