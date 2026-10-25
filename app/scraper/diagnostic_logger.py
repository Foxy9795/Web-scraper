"""
PriceHound Gen 6 — Diagnostic Scraper Telemetry & Failure Reason Classification.
Provides structured diagnostic logging per scrape attempt, classifying exact failure reasons
instead of ambiguous pass/fail booleans.
"""

from enum import Enum
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
import time
import logging

logger = logging.getLogger("pricehound.diagnostic")


class FailureReason(str, Enum):
    NONE = "NONE"                                       # Scrape succeeded
    DNS_OR_NETWORK_ERROR = "DNS_OR_NETWORK_ERROR"       # Connection reset, DNS failure
    HTTP_NON_200 = "HTTP_NON_200"                       # 404, 500, 503 from origin
    EMPTY_RESPONSE_BODY = "EMPTY_RESPONSE_BODY"         # Body length < 200 bytes
    WAF_CHALLENGE_BLOCKED = "WAF_CHALLENGE_BLOCKED"     # Cloudflare, Akamai, DataDome, Kasada interstitial
    CAPTCHA_TRIGGERED = "CAPTCHA_TRIGGERED"             # Interactive puzzle / turnstile unresolved
    MISSING_DOM_SELECTOR = "MISSING_DOM_SELECTOR"       # HTML returned but no known price selectors matched
    JSONLD_ABSENT = "JSONLD_ABSENT"                     # No Schema.org Product JSON-LD found
    EMBEDDED_STATE_ABSENT = "EMBEDDED_STATE_ABSENT"     # No framework state (__NEXT_DATA__, Shopify) found
    JS_RENDER_REQUIRED = "JS_RENDER_REQUIRED"           # Static L1/L2 received empty skeleton requiring headless browser
    PRICE_SANITIZER_REJECTED = "PRICE_SANITIZER_REJECTED" # Extracted price failed validity (e.g. 0, financing string, carousel)
    LOGIN_WALL_GATED = "LOGIN_WALL_GATED"               # Membership / auth gate required (e.g. Costco member-only)
    TIMEOUT = "TIMEOUT"                                 # Request exceeded time threshold
    UNKNOWN = "UNKNOWN"                                 # Unclassified exception


@dataclass
class ScrapeDiagnostic:
    url: str
    domain: str
    success: bool
    price_extracted: Optional[float] = None
    currency_extracted: Optional[str] = None
    title_extracted: Optional[str] = None
    winning_layer: Optional[str] = None
    layers_attempted: List[str] = field(default_factory=list)
    failure_reason: FailureReason = FailureReason.NONE
    failure_stage: Optional[str] = None
    status_code: Optional[int] = None
    body_length: int = 0
    waf_detected: Optional[str] = None
    duration_ms: float = 0.0
    suggested_action: Optional[str] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "domain": self.domain,
            "success": self.success,
            "price": self.price_extracted,
            "currency": self.currency_extracted,
            "title": self.title_extracted,
            "winning_layer": self.winning_layer,
            "layers_attempted": self.layers_attempted,
            "failure_reason": self.failure_reason.value,
            "failure_stage": self.failure_stage,
            "status_code": self.status_code,
            "body_length": self.body_length,
            "waf_detected": self.waf_detected,
            "duration_ms": round(self.duration_ms, 2),
            "suggested_action": self.suggested_action,
            "timestamp": self.timestamp,
        }


class DiagnosticCollector:
    """
    In-memory ring buffer of recent scrape diagnostics for audit & health endpoints.
    """

    def __init__(self, max_history: int = 500):
        self.max_history = max_history
        self._history: List[ScrapeDiagnostic] = []

    def record(self, diagnostic: ScrapeDiagnostic):
        self._history.append(diagnostic)
        if len(self._history) > self.max_history:
            self._history.pop(0)

        if not diagnostic.success:
            logger.info(
                f"[Scrape Diagnostic] FAILED {diagnostic.domain} -> Reason: {diagnostic.failure_reason.value} | "
                f"Stage: {diagnostic.failure_stage} | Suggestion: {diagnostic.suggested_action}"
            )
        else:
            logger.debug(
                f"[Scrape Diagnostic] SUCCESS {diagnostic.domain} -> ${diagnostic.price_extracted} via {diagnostic.winning_layer}"
            )

    def get_summary(self) -> Dict[str, Any]:
        if not self._history:
            return {"total": 0, "success_rate": 0.0, "failure_breakdown": {}}

        total = len(self._history)
        successes = sum(1 for d in self._history if d.success)
        failures = total - successes

        reasons: Dict[str, int] = {}
        for d in self._history:
            if not d.success:
                reasons[d.failure_reason.value] = reasons.get(d.failure_reason.value, 0) + 1

        return {
            "total_attempts": total,
            "successful_scrapes": successes,
            "failed_scrapes": failures,
            "success_rate_percent": round((successes / total) * 100, 1),
            "failure_reason_breakdown": reasons,
            "recent_diagnostics": [d.to_dict() for d in self._history[-20:]]
        }


# Global diagnostic instance
diagnostic_collector = DiagnosticCollector()
