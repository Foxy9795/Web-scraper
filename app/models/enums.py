from enum import Enum


class DataSource(str, Enum):
    SCRAPED_LIVE = "scraped_live"
    LIVE_SCRAPED = "scraped_live"  # Compatibility alias
    MANUAL_OVERRIDE = "manual_override"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    FLAGGED_ANOMALY = "flagged_anomaly"


class StoreTier(str, Enum):
    TIER_A = "tier_a"  # Major enterprise flagships (Amazon, Walmart, Target, Nike, Flipkart)
    TIER_B = "tier_b"  # Established regional/specialty merchants (Best Buy, Newegg, Croma, Myntra)
    TIER_C = "tier_c"  # Independent/long-tail merchants


class StoreStatus(str, Enum):
    SUPPORTED = "supported"        # Verified multi-product scraping gate passed
    EXPERIMENTAL = "experimental"  # In-progress testing
    UNVERIFIED = "unverified"      # Registered domain, not yet validated


class CountryCode(str, Enum):
    US = "US"
    IN = "IN"
    GLOBAL = "GLOBAL"
