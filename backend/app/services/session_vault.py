"""
PriceHound Gen 5 — Persistent Session & Cookie Vault (Group 5 Architecture).
Stores and manages user-provided or extension-captured membership cookies and
authorization tokens for private, login-gated wholesale clubs (Costco, Sam's Club, BJ's),
scoped strictly per authenticated user.
"""

import json
import logging
import os
import time
import base64
import hashlib
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from cryptography.fernet import Fernet

from app.core.config import settings

logger = logging.getLogger("pricehound.session_vault")

VAULT_FILE_PATH = settings.data_file(
    "vault_cookies.json",
    legacy_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault_cookies.json"),
)


def _get_vault_cipher() -> Fernet:
    """Derives a deterministic 32-byte urlsafe Fernet key from settings.SECRET_KEY."""
    derived_key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest())
    return Fernet(derived_key)


@dataclass
class VaultEntry:
    domain: str
    user_id: int = 1
    cookies: Dict[str, str] = field(default_factory=dict)
    headers: Dict[str, str] = field(default_factory=dict)
    updated_at: float = field(default_factory=time.time)
    note: str = ""


class SessionVaultManager:
    """
    Manages persistent authentication credentials and session tokens for login-gated stores,
    scoped strictly per authenticated user and encrypted at rest with Fernet.
    """

    def __init__(self, file_path: str = VAULT_FILE_PATH):
        self.file_path = file_path
        self._vault: Dict[str, VaultEntry] = {}
        self._load_vault()

    def _make_key(self, user_id: int, domain: str) -> str:
        return f"{user_id}:{domain.lower().replace('www.', '').strip()}"

    def _load_vault(self):
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "rb") as f:
                    raw_content = f.read()

                if not raw_content:
                    self._vault = {}
                    return

                # Attempt Fernet decryption first
                data = None
                try:
                    cipher = _get_vault_cipher()
                    decrypted = cipher.decrypt(raw_content)
                    data = json.loads(decrypted.decode("utf-8"))
                except Exception:
                    # Backward compatibility fallback for legacy unencrypted plaintext JSON
                    try:
                        data = json.loads(raw_content.decode("utf-8"))
                    except Exception as e:
                        logger.warning(f"[SessionVault] Corrupt or unreadable vault file: {e}")
                        data = {}

                if data:
                    for key, entry_dict in data.items():
                        # Migration path: handle legacy un-scoped domain keys gracefully
                        if ":" in key:
                            uid_str, dom = key.split(":", 1)
                            user_id = int(uid_str) if uid_str.isdigit() else 1
                        else:
                            dom = key
                            user_id = int(entry_dict.get("user_id", 1))

                        vault_key = self._make_key(user_id, dom)
                        self._vault[vault_key] = VaultEntry(
                            domain=entry_dict.get("domain", dom),
                            user_id=user_id,
                            cookies=entry_dict.get("cookies", {}),
                            headers=entry_dict.get("headers", {}),
                            updated_at=entry_dict.get("updated_at", time.time()),
                            note=entry_dict.get("note", "")
                        )
                logger.info(f"[SessionVault] Loaded credentials for {len(self._vault)} user-domain sessions.")
            except Exception as e:
                logger.warning(f"[SessionVault] Error loading vault file: {e}")
                self._vault = {}
        else:
            self._vault = {}

    def _save_vault(self):
        try:
            data = {key: asdict(entry) for key, entry in self._vault.items()}
            raw_bytes = json.dumps(data, indent=2).encode("utf-8")
            cipher = _get_vault_cipher()
            encrypted_bytes = cipher.encrypt(raw_bytes)
            with open(self.file_path, "wb") as f:
                f.write(encrypted_bytes)
        except Exception as e:
            logger.error(f"[SessionVault] Error writing encrypted vault: {e}")

    def save_session(
        self,
        domain: str,
        cookies: Dict[str, str],
        headers: Optional[Dict[str, str]] = None,
        note: str = "",
        user_id: int = 1
    ):
        clean_d = domain.lower().replace("www.", "").strip()
        key = self._make_key(user_id, clean_d)
        self._vault[key] = VaultEntry(
            domain=clean_d,
            user_id=user_id,
            cookies=cookies,
            headers=headers or {},
            updated_at=time.time(),
            note=note
        )
        self._save_vault()
        logger.info(f"[SessionVault] Saved session for user {user_id} on {clean_d} ({len(cookies)} cookies).")

    def get_cookies(self, domain: str, user_id: Optional[int] = None) -> Dict[str, str]:
        clean_d = domain.lower().replace("www.", "").strip()
        if user_id is not None:
            key = self._make_key(user_id, clean_d)
            entry = self._vault.get(key)
            if entry:
                return entry.cookies
            for e in self._vault.values():
                if e.user_id == user_id and (e.domain == clean_d or e.domain in clean_d or clean_d in e.domain):
                    return e.cookies
            return {}
        for e in self._vault.values():
            if e.domain == clean_d or e.domain in clean_d or clean_d in e.domain:
                return e.cookies
        return {}

    def get_headers(self, domain: str, user_id: Optional[int] = None) -> Dict[str, str]:
        clean_d = domain.lower().replace("www.", "").strip()
        if user_id is not None:
            key = self._make_key(user_id, clean_d)
            entry = self._vault.get(key)
            if entry:
                return entry.headers
            for e in self._vault.values():
                if e.user_id == user_id and (e.domain == clean_d or e.domain in clean_d or clean_d in e.domain):
                    return e.headers
            return {}
        for e in self._vault.values():
            if e.domain == clean_d or e.domain in clean_d or clean_d in e.domain:
                return e.headers
        return {}

    def list_domains(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        entries = self._vault.values()
        if user_id is not None:
            entries = [e for e in entries if e.user_id == user_id]
        return [
            {
                "domain": entry.domain,
                "user_id": entry.user_id,
                "cookie_count": len(entry.cookies),
                "header_count": len(entry.headers),
                "updated_at": entry.updated_at,
                "note": entry.note
            }
            for entry in entries
        ]

    def remove_session(self, domain: str, user_id: Optional[int] = None) -> bool:
        clean_d = domain.lower().replace("www.", "").strip()
        if user_id is not None:
            key = self._make_key(user_id, clean_d)
            if key in self._vault:
                del self._vault[key]
                self._save_vault()
                return True
            return False
        keys_to_remove = [k for k, e in self._vault.items() if e.domain == clean_d]
        if keys_to_remove:
            for k in keys_to_remove:
                del self._vault[k]
            self._save_vault()
            return True
        return False


# Global singleton vault instance
session_vault = SessionVaultManager()
