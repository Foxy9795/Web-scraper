from urllib.parse import urlparse
from typing import Dict, Any, List
from app.services.currency import convert_currency

TIER_TRUST_BASE: Dict[str, int] = {
    "tier_a": 95,
    "tier_b": 90,
    "tier_c": 80,
}

KNOWN_ENTERPRISE_DOMAINS: List[str] = [
    "amazon.com", "amazon.in", "walmart.com", "target.com", "bestbuy.com",
    "nike.com", "newegg.com", "costco.com", "bhphotovideo.com", "flipkart.com",
    "myntra.com", "croma.com", "ajio.com", "reliancedigital.in", "apple.com"
]


def calculate_url_trust_score(
    url: str,
    current_price: float = 0.0,
    currency: str = "USD",
    store_tier: str = "tier_b"
) -> Dict[str, Any]:
    """
    Calculates an authoritative 0-100 Trust Score for an e-commerce product URL.
    Factors evaluated:
    - Protocol security (HTTPS vs insecure HTTP)
    - Retailer classification tier
    - Direct domain verification against enterprise registries
    - Price anomaly detection (USD magnitude check)
    """
    score = TIER_TRUST_BASE.get(store_tier.lower(), 80)
    reasons: List[str] = []

    parsed = urlparse(url or "")
    domain = parsed.netloc.lower().removeprefix("www.")

    if parsed.scheme == "https":
        score += 5
        reasons.append("Secure HTTPS protocol verified (+5)")
    else:
        score -= 25
        reasons.append("Insecure unencrypted HTTP protocol warning (-25)")

    if any(k in domain for k in KNOWN_ENTERPRISE_DOMAINS):
        score += 5
        reasons.append("Verified enterprise retailer domain (+5)")
    else:
        reasons.append("Independent merchant domain")

    if current_price > 0:
        # Normalize to USD for cross-currency price sanity checks
        usd_price = convert_currency(current_price, currency, "USD")
        if usd_price is None:
            reasons.append(f"Price magnitude not checked: no exchange rate for {(currency or 'USD').upper()}")
        elif 0.50 <= usd_price <= 30000.0:
            reasons.append("Price within standard commercial consumer bounds")
        elif usd_price < 0.10 or usd_price > 100000.0:
            score -= 20
            reasons.append("Extreme price magnitude anomaly detected (-20)")

    final_score = max(0, min(100, score))
    
    if final_score >= 90:
        level = "EXCELLENT"
    elif final_score >= 80:
        level = "HIGH"
    elif final_score >= 65:
        level = "MODERATE"
    else:
        level = "CAUTION"

    return {
        "trust_score": final_score,
        "trust_level": level,
        "domain": domain,
        "reasons": reasons
    }
