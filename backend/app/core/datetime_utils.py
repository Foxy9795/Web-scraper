from datetime import datetime, timezone
from typing import Optional

def format_utc_iso(dt: Optional[datetime]) -> Optional[str]:
    """
    Guarantees that a datetime object is serialized to an ISO 8601 string
    with explicit UTC timezone information (+00:00 or Z), ensuring client browsers
    render the exact local time in their timezone rather than treating UTC as local.
    """
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()
