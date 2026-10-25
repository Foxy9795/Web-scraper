import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import bcrypt
import jwt
from jwt import PyJWTError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Revocation registry for invalidated JWTs (token_sha256 -> expiry_timestamp). Kept in memory for the hot path and mirrored to a file in the
# runtime data directory, so a restart does not make logged-out tokens valid again. (One process; a multi-worker deployment needs a shared store.)
_REVOKED_TOKENS: Dict[str, float] = {}
_revocations_loaded = False


def _revocations_path() -> str:
    return settings.data_path("revoked_tokens.json")


def _load_revocations_once() -> None:
    global _revocations_loaded
    if _revocations_loaded:
        return
    _revocations_loaded = True
    try:
        with open(_revocations_path(), "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        now = time.time()
        for token_hash, exp in stored.items():
            if isinstance(exp, (int, float)) and exp >= now:
                _REVOKED_TOKENS.setdefault(token_hash, float(exp))
    except FileNotFoundError:
        pass
    except Exception:
        logger.warning("Could not read the token revocation file; logged-out tokens from before this start may be accepted again.", exc_info=True)


def _persist_revocations() -> None:
    try:
        path = _revocations_path()
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(_REVOKED_TOKENS, fh)
        os.replace(tmp, path)
    except Exception:
        logger.warning("Could not persist the token revocation list; the logout holds until the server restarts.", exc_info=True)


def _clean_expired_revocations():
    """Purges expired tokens from the revocation registry to avoid memory leaks."""
    now = time.time()
    expired = [k for k, exp in _REVOKED_TOKENS.items() if exp < now]
    for k in expired:
        _REVOKED_TOKENS.pop(k, None)


def revoke_token(token: str, expires_at: Optional[float] = None) -> None:
    """Adds a JWT to the server-side revocation blocklist."""
    if not token:
        return
    _load_revocations_once()
    _clean_expired_revocations()
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    # If no expiry provided, revoke for maximum default lifetime (7 days)
    exp = expires_at or (time.time() + settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    _REVOKED_TOKENS[token_hash] = exp
    _persist_revocations()


def is_token_revoked(token: str) -> bool:
    """Checks whether a JWT has been explicitly revoked."""
    if not token:
        return False
    _load_revocations_once()
    _clean_expired_revocations()
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if token_hash in _REVOKED_TOKENS:
        if _REVOKED_TOKENS[token_hash] >= time.time():
            return True
        else:
            _REVOKED_TOKENS.pop(token_hash, None)
    return False


API_KEY_HASH_PREFIX = "sha256$"


def hash_api_key(raw_key: str) -> str:
    """
    One-way digest stored in place of a personal API key. Keys are 256-bit random tokens, so an
    unsalted SHA-256 is sufficient (and keeps equality lookups indexable) while a leaked database
    no longer yields usable credentials.
    """
    return API_KEY_HASH_PREFIX + hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def _prehash_password(password: str) -> bytes:
    """
    Pre-hashes password with SHA-256 to ensure consistent length and safely avoid bcrypt's 72-byte truncation limit.
    """
    return hashlib.sha256(password.encode("utf-8")).hexdigest().encode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        prehashed = _prehash_password(plain_password)
        return bcrypt.checkpw(prehashed, hashed_password.encode("utf-8"))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    prehashed = _prehash_password(password)
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(prehashed, salt).decode("utf-8")


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    if is_token_revoked(token):
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except PyJWTError:
        return None

