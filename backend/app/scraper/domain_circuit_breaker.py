"""
PriceHound Gen 6 — Domain Circuit Breaker & Anti-Ban Pacing.
Implements the Circuit Breaker pattern (CLOSED -> OPEN -> HALF_OPEN) per retailer domain
to prevent IP burning, rate-limit cascades, and aggressive WAF locks.
"""

import time
import asyncio
import logging
from enum import Enum
from typing import Dict, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("pricehound.circuit_breaker")


class CircuitState(str, Enum):
    CLOSED = "CLOSED"       # Normal operation (requests pass through)
    OPEN = "OPEN"           # Tripped due to repeated blocks (requests fail fast or escalate to maximum stealth)
    HALF_OPEN = "HALF_OPEN" # Testing single probe request to check if rate limits expired


@dataclass
class DomainHealthRecord:
    domain: str
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0.0
    last_success_time: float = 0.0
    cooldown_seconds: float = 60.0
    failure_threshold: int = 3


class DomainCircuitBreaker:
    """
    Thread-safe and async-safe circuit breaker registry for e-commerce domains.
    """

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 60.0):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._domains: Dict[str, DomainHealthRecord] = {}
        self._lock = asyncio.Lock()

    def _get_or_create(self, domain: str) -> DomainHealthRecord:
        clean_d = domain.lower().replace("www.", "").strip()
        if clean_d not in self._domains:
            self._domains[clean_d] = DomainHealthRecord(
                domain=clean_d,
                failure_threshold=self.failure_threshold,
                cooldown_seconds=self.cooldown_seconds
            )
        return self._domains[clean_d]

    async def can_execute(self, domain: str) -> bool:
        """
        Returns True if the domain circuit is closed or ready for a half-open probe.
        """
        async with self._lock:
            rec = self._get_or_create(domain)
            now = time.time()

            if rec.state == CircuitState.CLOSED:
                return True

            if rec.state == CircuitState.OPEN:
                if now - rec.last_failure_time >= rec.cooldown_seconds:
                    logger.info(f"[CircuitBreaker] {domain} cooldown elapsed. Transitioning OPEN -> HALF_OPEN.")
                    rec.state = CircuitState.HALF_OPEN
                    return True
                return False

            if rec.state == CircuitState.HALF_OPEN:
                # Allow single probe request
                return True

            return True

    async def record_success(self, domain: str):
        """
        Records a successful scrape, resetting failure counters and closing the circuit.
        """
        async with self._lock:
            rec = self._get_or_create(domain)
            rec.success_count += 1
            rec.last_success_time = time.time()
            if rec.state != CircuitState.CLOSED:
                logger.info(f"[CircuitBreaker] {domain} recovered. Transitioning {rec.state.value} -> CLOSED.")
            rec.state = CircuitState.CLOSED
            rec.failure_count = 0

    async def record_failure(self, domain: str, error_reason: str = "blocked"):
        """
        Records a blocked request or 429/403/CAPTCHA. Tripps circuit if threshold is reached.
        """
        async with self._lock:
            rec = self._get_or_create(domain)
            rec.failure_count += 1
            rec.last_failure_time = time.time()

            if rec.failure_count >= rec.failure_threshold and rec.state != CircuitState.OPEN:
                rec.state = CircuitState.OPEN
                logger.warning(
                    f"[CircuitBreaker TRIPPED] {domain} reached {rec.failure_count} consecutive failures ({error_reason}). "
                    f"Circuit OPEN for {rec.cooldown_seconds}s cooldown."
                )

    def get_status(self, domain: str) -> Dict[str, any]:
        """Returns health diagnostics for admin telemetry."""
        rec = self._get_or_create(domain)
        return {
            "domain": rec.domain,
            "state": rec.state.value,
            "failure_count": rec.failure_count,
            "success_count": rec.success_count,
            "last_failure": rec.last_failure_time,
            "last_success": rec.last_success_time
        }


# Global singleton instance
domain_circuit_breaker = DomainCircuitBreaker()
