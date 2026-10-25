"""
adaptive_fingerprint_rotator.py — Autonomous TLS Fingerprint Morphing & Browser Profile Rotator.

Eliminates static TLS fingerprint bans on Cloudflare, Akamai, Datadome, and Kasada:
- Manages a pool of modern browser TLS signatures (Chrome, Safari iOS/macOS, Edge)
- Learns optimal fingerprint configurations per domain based on historical success rates
- Automatically cycles to fallback fingerprints when encountering 403 / WAF challenges
- Prevents fingerprint stagnation across recurring scrape cycles
"""

from __future__ import annotations

import logging
import random
import time
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field

from app.scraper.browser_identity import CHROME_TARGET, CHROME_PREV_TARGET

logger = logging.getLogger("pricehound.fingerprint_rotator")

SUPPORTED_PROFILES = [
    CHROME_TARGET,
    CHROME_PREV_TARGET,
    "safari17_0",
    "safari15_5",
    "edge101"
]

DOMAIN_DEFAULT_PREFERENCES: Dict[str, List[str]] = {
    "walmart.com": ["safari17_0", "safari15_5", CHROME_TARGET],
    "target.com": [CHROME_TARGET, "edge101", "safari17_0"],
    "bestbuy.com": [CHROME_TARGET, "safari17_0", CHROME_PREV_TARGET],
    "amazon.com": [CHROME_TARGET, CHROME_PREV_TARGET, "edge101"],
    "newegg.com": [CHROME_TARGET, CHROME_PREV_TARGET, "edge101"],
    "nike.com": ["safari17_0", CHROME_TARGET, "safari15_5"]
}


class ProfileTelemetry(BaseModel):
    success_count: int = 0
    failure_count: int = 0
    challenge_count: int = 0
    last_used: float = Field(default_factory=time.time)
    consecutive_failures: int = 0


class AdaptiveFingerprintRotator:
    """
    State machine that selects and evolves optimal TLS fingerprints for each retail domain.
    """
    _domain_history: Dict[str, Dict[str, ProfileTelemetry]] = {}

    @classmethod
    def get_optimal_profile(cls, domain: str) -> str:
        """
        Returns the optimal TLS impersonation profile for a target domain.
        """
        clean_d = (domain or "").lower().removeprefix("www.").strip()
        if clean_d not in cls._domain_history:
            cls._domain_history[clean_d] = {p: ProfileTelemetry() for p in SUPPORTED_PROFILES}

        history = cls._domain_history[clean_d]
        candidates = list(SUPPORTED_PROFILES)

        # Prioritize domain-specific preferred profiles if available
        for preferred in reversed(DOMAIN_DEFAULT_PREFERENCES.get(clean_d, [])):
            if preferred in candidates:
                candidates.remove(preferred)
                candidates.insert(0, preferred)

        # Filter out profiles that currently have high consecutive failure/challenge counts (>2)
        viable = [p for p in candidates if history[p].consecutive_failures < 3]
        if not viable:
            # If all are exhausted, reset the lowest-failed profile
            viable = sorted(candidates, key=lambda p: history[p].consecutive_failures)

        selected = viable[0]
        history[selected].last_used = time.time()
        return selected

    @classmethod
    def record_outcome(
        cls,
        domain: str,
        profile: str,
        status_code: int,
        is_challenge: bool = False
    ) -> None:
        """
        Updates profile reputation telemetry after a request finishes.
        """
        clean_d = (domain or "").lower().removeprefix("www.").strip()
        if clean_d not in cls._domain_history:
            cls._domain_history[clean_d] = {p: ProfileTelemetry() for p in SUPPORTED_PROFILES}

        rec = cls._domain_history[clean_d].get(profile)
        if not rec:
            rec = ProfileTelemetry()
            cls._domain_history[clean_d][profile] = rec

        rec.last_used = time.time()

        if is_challenge or status_code in (403, 429, 503):
            rec.failure_count += 1
            rec.consecutive_failures += 1
            if is_challenge:
                rec.challenge_count += 1
            logger.debug(f"[FingerprintRotator] {clean_d}: {profile} penalty recorded (status={status_code}, challenge={is_challenge})")
        elif status_code < 400:
            rec.success_count += 1
            rec.consecutive_failures = 0

    @classmethod
    def get_domain_telemetry(cls, domain: str) -> Dict[str, Any]:
        clean_d = (domain or "").lower().removeprefix("www.").strip()
        if clean_d not in cls._domain_history:
            return {"domain": clean_d, "profiles": {}}
        return {
            "domain": clean_d,
            "profiles": {p: data.model_dump() for p, data in cls._domain_history[clean_d].items()}
        }
