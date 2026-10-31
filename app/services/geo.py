"""Where a postal code is, from free public sources only (no Google Maps, no key):

  * India: the India Post pincode API (api.postalpincode.in) -> state, district, post-office names.
  * Everywhere else: Zippopotam.us (api.zippopotam.us/{cc}/{postcode}) -> place, state, lat/lon.
  * GeoNames postal dumps are used ONLY when a per-country file is already in <data>/geonames/<CC>.txt (tab separated, GeoNames' own layout); nothing is downloaded.

The answer carries the source and when it was read. A code no source knows is reported as {"found": False, "reason": ...}: never invented. Answers are cached in memory and
in <data>/geo_cache.json (postal geography does not change from day to day), so the pages do not call the APIs again at every visit.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger("pricehound.geo")

_TIMEOUT = 8.0
_MEM: Dict[str, Dict[str, Any]] = {}


import logging as _logging


class _PinRedactFilter(_logging.Filter):
    """Postcodes are personal data: the PIN lookups' request lines are not written to the log."""

    def filter(self, record: _logging.LogRecord) -> bool:
        try:
            text = record.getMessage()
        except Exception:
            return True
        return not ("postalpincode.in" in text or "zippopotam.us" in text)


_logging.getLogger("httpx").addFilter(_PinRedactFilter())


def dest_key(country: str, postcode: str) -> str:
    """The key used everywhere for a destination: "IN-500032" (spaces removed, upper case)."""
    compact = re.sub(r"\s+", "", postcode or "").upper()
    return f"{(country or '').upper()}-{compact}"


def _cache_path() -> Path:
    from app.core.config import settings
    return Path(settings.data_path("geo_cache.json"))


def _load_disk() -> Dict[str, Any]:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_disk(key: str, value: Dict[str, Any]) -> None:
    try:
        data = _load_disk()
        data[key] = value
        _cache_path().write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        logger.debug("geo cache not written", exc_info=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _geonames_lookup(country: str, postcode: str) -> Optional[Dict[str, Any]]:
    """Only an already-present GeoNames file. Columns: country, postal, place, admin1, admin1code, admin2, admin2code, admin3, admin3code, lat, lon, accuracy."""
    try:
        from app.core.config import settings
        path = Path(settings.DATA_DIR) / "geonames" / f"{country.upper()}.txt"
        if not path.is_file():
            return None
        want = re.sub(r"\s+", "", postcode).upper()
        with path.open(encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                cols = line.rstrip("\n").split("\t")
                if len(cols) >= 11 and re.sub(r"\s+", "", cols[1]).upper() == want:
                    return {"found": True, "country": country.upper(), "postcode": postcode, "place": cols[2], "state": cols[3], "state_code": cols[4],
                            "lat": float(cols[9]) if cols[9] else None, "lon": float(cols[10]) if cols[10] else None, "source": "geonames file (already present)"}
    except Exception:
        logger.debug("geonames lookup failed", exc_info=True)
    return None


async def _india_post(client: httpx.AsyncClient, pin: str) -> Dict[str, Any]:
    r = await client.get(f"https://api.postalpincode.in/pincode/{pin}")
    r.raise_for_status()
    data = r.json()
    block = data[0] if isinstance(data, list) and data else {}
    offices = block.get("PostOffice") or []
    if block.get("Status") != "Success" or not offices:
        return {"found": False, "reason": f"India Post has no PIN {pin} ({block.get('Message') or 'no offices listed'})"}
    first = offices[0]
    return {"found": True, "country": "IN", "postcode": pin, "place": first.get("Name"), "district": first.get("District"), "state": first.get("State"),
            "offices": [o.get("Name") for o in offices][:8], "delivery_status": first.get("DeliveryStatus"), "source": "api.postalpincode.in (India Post)"}


async def _zippopotam(client: httpx.AsyncClient, country: str, postcode: str) -> Dict[str, Any]:
    code = postcode.split(" ")[0] if country.upper() in ("GB", "CA") else postcode        # Zippopotam wants the outward code for GB / the FSA for CA
    r = await client.get(f"https://api.zippopotam.us/{country.lower()}/{code}")
    if r.status_code == 404:
        return {"found": False, "reason": f"Zippopotam.us has no {country.upper()} postcode {postcode}"}
    r.raise_for_status()
    place = (r.json().get("places") or [{}])[0]
    return {"found": True, "country": country.upper(), "postcode": postcode, "place": place.get("place name"), "state": place.get("state"),
            "state_code": place.get("state abbreviation"),
            "lat": float(place["latitude"]) if place.get("latitude") else None, "lon": float(place["longitude"]) if place.get("longitude") else None,
            "source": "api.zippopotam.us"}


async def lookup_postcode(country: str, postcode: str, *, client: Optional[httpx.AsyncClient] = None) -> Dict[str, Any]:
    """{found, place, state, ..., source, observed_at} for a postal code, or {found: False, reason}. Never raises."""
    country, postcode = (country or "").upper(), re.sub(r"\s+", " ", (postcode or "").strip()).upper()
    key = dest_key(country, postcode)
    if key in _MEM:
        return _MEM[key]
    disk = _load_disk().get(key)
    if isinstance(disk, dict) and disk.get("found"):
        _MEM[key] = disk
        return disk
    result = _geonames_lookup(country, postcode)
    if result is None:
        try:
            async with (httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) if client is None else _Borrow(client)) as c:
                result = await (_india_post(c, postcode) if country == "IN" else _zippopotam(c, country, postcode))
        except Exception as exc:
            return {"found": False, "reason": f"postcode services unreachable ({type(exc).__name__})", "observed_at": _now()}      # not cached: try again next time
    result["observed_at"] = _now()
    if result.get("found"):
        _MEM[key] = result
        _save_disk(key, result)
    return result


class _Borrow:
    """Lets a caller-supplied client be used in `async with` without being closed."""
    def __init__(self, client):
        self.client = client

    async def __aenter__(self):
        return self.client

    async def __aexit__(self, *a):
        return False
