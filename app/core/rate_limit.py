import os
from slowapi import Limiter
from slowapi.util import get_remote_address

# Enable rate limiting by default; configurable via environment for tests/benchmarks
_RATE_LIMIT_ENABLED = os.getenv("PRICEHOUND_RATE_LIMIT_ENABLED", "true").lower() not in ("false", "0", "no")

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["300/minute"],
    enabled=_RATE_LIMIT_ENABLED,
    storage_uri="memory://",
)

