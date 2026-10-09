"""
browser_profile_storage.py — Persistent Browser Profile Management.
Inspired by Botasaurus persistent user_data_dir architecture.

Maintains isolated per-domain user data directories (cookies, localStorage,
IndexedDB, and cache) so Playwright and Camoufox appear as returning trusted
human sessions on retail targets (Amazon, Nike, Best Buy, Walmart, Newegg).
"""

import os
import shutil
import logging
from typing import Optional

from app.core.config import settings

logger = logging.getLogger("pricehound.browser_profile_storage")

BASE_PROFILES_DIR = os.path.join(os.path.abspath(settings.DATA_DIR), "browser_profiles")


class BrowserProfileStorage:
    """
    Manages filesystem-backed user data directories for browser sessions.
    """

    def __init__(self, base_dir: str = BASE_PROFILES_DIR):
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)

    def get_profile_dir(self, domain: str) -> str:
        """
        Returns the absolute path to the persistent user data directory for a given domain.
        Creates the directory if it does not exist.
        """
        clean_d = domain.lower().removeprefix("www.").replace(":", "_").strip()
        profile_path = os.path.join(self.base_dir, clean_d)
        os.makedirs(profile_path, exist_ok=True)
        return profile_path

    def clear_profile(self, domain: str) -> bool:
        """
        Clears corrupted or blocked session data for a specific domain.
        """
        clean_d = domain.lower().removeprefix("www.").replace(":", "_").strip()
        profile_path = os.path.join(self.base_dir, clean_d)
        if os.path.exists(profile_path):
            try:
                shutil.rmtree(profile_path, ignore_errors=True)
                os.makedirs(profile_path, exist_ok=True)
                logger.info(f"[BrowserProfile] Cleared profile directory for {clean_d}")
                return True
            except Exception as e:
                logger.warning(f"[BrowserProfile] Could not clear profile for {clean_d}: {e}")
                return False
        return True


browser_profile_storage = BrowserProfileStorage()
