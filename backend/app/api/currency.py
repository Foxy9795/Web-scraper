"""Exchange rates the dashboard converts with: the server's own table, with the date it was fetched and whether it is live."""
from datetime import datetime, timezone

from fastapi import APIRouter

from app.services.currency import get_current_exchange_rates, get_exchange_rate_metadata

router = APIRouter(prefix="/currency", tags=["currency"])


@router.get("/rates")
async def exchange_rates():
    """Units per 1 USD. `as_of` is when the rates were fetched (null while only the built-in baseline table is in use: then `is_live` is false and the
    figures are approximate). No fetch happens here; the scheduler refreshes the table."""
    meta = get_exchange_rate_metadata()
    stamp = meta.get("last_updated")
    return {
        "base": "USD",
        "rates": dict(get_current_exchange_rates()),
        "is_live": bool(meta.get("is_live")),
        "as_of": datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat() if stamp else None,
        "source": "open.er-api.com / frankfurter.app" if meta.get("is_live") else "built-in baseline table (approximate)",
    }
