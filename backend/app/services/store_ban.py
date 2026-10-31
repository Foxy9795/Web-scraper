"""Stores that have banned the owner's address, and the log of listings removed because their page is gone (404).

A banned store is never contacted again by this app (no scrape, no rescrape, no extension queue entry): every further request to a store that already blocked the address
can only make the block longer. Marks last 14 days; the seed list below is permanent (the owner saw the store's own "Access is temporarily restricted" page).
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from app.core.config import settings

logger = logging.getLogger("pricehound.store_ban")
BAN_DAYS = 14
SEED_BANS = {"hoka.com": "the store showed 'Access is temporarily restricted' to the owner's address (2026-10-30)"}
BAN_PHRASES = ("access is temporarily restricted", "we detected unusual activity from your device or network")


def _host(url_or_host: str) -> str:
    text = (url_or_host or "").strip().lower()
    host = (urlparse(text).hostname or "") if "://" in text else text.split("/")[0]
    return host.removeprefix("www.")


def _file() -> str:
    return settings.data_path("banned_hosts.json")


def _load() -> dict:
    try:
        with open(_file(), encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def looks_banned(html: str) -> bool:
    """The store's own ban page: short, and it says access is restricted because of unusual activity from the visitor's address."""
    low = (html or "")[:60000].lower()
    return len(html or "") < 80000 and any(p in low for p in BAN_PHRASES)


def mark(url_or_host: str, why: str = "") -> None:
    host = _host(url_or_host)
    if not host:
        return
    data = _load()
    data[host] = {"since": datetime.now(timezone.utc).isoformat(), "why": why[:200]}
    try:
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        logger.warning("Store %s banned this address: it will not be contacted again for %d days", host, BAN_DAYS)
    except OSError:
        logger.debug("could not save the ban list", exc_info=True)


def is_banned(url_or_host: str) -> bool:
    host = _host(url_or_host)
    if not host:
        return False
    if any(host == s or host.endswith("." + s) for s in SEED_BANS):
        return True
    entry = _load().get(host)
    if not entry:
        return False
    try:
        return datetime.now(timezone.utc) - datetime.fromisoformat(entry["since"]) < timedelta(days=BAN_DAYS)
    except (KeyError, ValueError):
        return False


def log_removal(listing, why: str) -> None:
    """One dated line per removed listing (data/removals/YYYY-MM.jsonl), so a removal can always be traced and the page re-added by hand."""
    try:
        now = datetime.now(timezone.utc)
        folder = os.path.dirname(settings.data_path("removals", "x"))
        os.makedirs(folder, exist_ok=True)
        row = {"removed_at": now.isoformat(), "reason": why, "listing_id": getattr(listing, "id", None), "product_id": getattr(listing, "product_id", None),
               "url": getattr(listing, "url", None), "last_price": getattr(listing, "current_price", None), "currency": getattr(listing, "currency", None)}
        with open(os.path.join(folder, f"{now:%Y-%m}.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:
        logger.debug("could not log a removal", exc_info=True)
