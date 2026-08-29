"""
PriceHound Gen 5 — Persistent Session & Cookie Vault (Group 5 Architecture).
Stores and manages user-provided or extension-captured membership cookies and
authorization tokens for private, login-gated wholesale clubs (Costco, Sam's Club, BJ's).
"""

import json
import logging
import os
import time
from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict

logger = logging.getLogger("pricehound.session_vault")

VAULT_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "vault_cookies.json"
)


@dataclass
class VaultEntry:
    domain: str
    cookies: Dict[str, str] = field(default_factory=dict)
    headers: Dict[str, str] = field(default_factory=dict)
    updated_at: float = field(default_factory=time.time)
    note: str = ""


class SessionVaultManager:
    """
    Manages persistent authentication credentials and session tokens for login-gated stores.
    """

    def __init__(self, file_path: str = VAULT_FILE_PATH):
        self.file_path = file_path
        self._vault: Dict[str, VaultEntry] = {}
        self._load_vault()

    def _load_vault(self):
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for domain, entry_dict in data.items():
                        self._vault[domain.lower()] = VaultEntry(
                            domain=entry_dict.get("domain", domain),
                            cookies=entry_dict.get("cookies", {}),
                            headers=entry_dict.get("headers", {}),
                            updated_at=entry_dict.get("updated_at", time.time()),
                            note=entry_dict.get("note", "")
                        )
                logger.info(f"[SessionVault] Loaded credentials for {len(self._vault)} domains.")
            except Exception as e:
                logger.warning(f"[SessionVault] Error loading vault file: {e}")
                self._vault = {}
        else:
            self._vault = {}

    def _save_vault(self):
        try:
            data = {domain: asdict(entry) for domain, entry in self._vault.items()}
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"[SessionVault] Error writing to vault: {e}")

    def save_session(
        self,
        domain: str,
        cookies: Dict[str, str],
        headers: Optional[Dict[str, str]] = None,
        note: str = ""
    ):
        clean_d = domain.lower().replace("www.", "").strip()
        self._vault[clean_d] = VaultEntry(
            domain=clean_d,
            cookies=cookies,
            headers=headers or {},
            updated_at=time.time(),
            note=note
        )
        self._save_vault()
        logger.info(f"[SessionVault] Saved session for {clean_d} ({len(cookies)} cookies).")

    def get_cookies(self, domain: str) -> Dict[str, str]:
        clean_d = domain.lower().replace("www.", "").strip()
        entry = self._vault.get(clean_d)
        if entry:
            return entry.cookies
        # Partial match
        for d, e in self._vault.items():
            if d in clean_d or clean_d in d:
                return e.cookies
        return {}

    def get_headers(self, domain: str) -> Dict[str, str]:
        clean_d = domain.lower().replace("www.", "").strip()
        entry = self._vault.get(clean_d)
        if entry:
            return entry.headers
        for d, e in self._vault.items():
            if d in clean_d or clean_d in d:
                return e.headers
        return {}

    def list_domains(self) -> List[Dict[str, any]]:
        return [
            {
                "domain": entry.domain,
                "cookie_count": len(entry.cookies),
                "header_count": len(entry.headers),
                "updated_at": entry.updated_at,
                "note": entry.note
            }
            for entry in self._vault.values()
        ]

    def remove_session(self, domain: str) -> bool:
        clean_d = domain.lower().replace("www.", "").strip()
        if clean_d in self._vault:
            del self._vault[clean_d]
            self._save_vault()
            return True
        return False


# Global singleton vault instance
session_vault = SessionVaultManager()
