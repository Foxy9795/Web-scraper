import math
import re
import logging
from typing import Optional

logger = logging.getLogger("pricehound.vat_resolver")

VAT_RATES = {
    "de": 0.19,   # Germany
    "at": 0.20,   # Austria
    "fr": 0.20,   # France
    "uk": 0.20,   # UK
    "co.uk": 0.20,
    "it": 0.22,   # Italy
    "es": 0.21,   # Spain
    "nl": 0.21,   # Netherlands
    "be": 0.21,   # Belgium
    "pl": 0.23,   # Poland
    "se": 0.25,   # Sweden
    "dk": 0.25,   # Denmark
    "no": 0.25,   # Norway
    "fi": 0.255,  # Finland
    "ie": 0.23,   # Ireland
    "pt": 0.23,   # Portugal
    "ch": 0.081,  # Switzerland
    "cz": 0.21,   # Czechia
}

def _snap_retail_cents(calc: float) -> float:
    """Snap VAT-computed totals within 2 cents of .00 or .99 to the closer retail price point."""
    candidates = (float(round(calc)), round(math.floor(calc) + 0.99, 2))
    nearest = min(candidates, key=lambda c: abs(calc - c))
    return nearest if abs(calc - nearest) <= 0.02 else calc


def resolve_gross_price(net_price: float, html: str, domain: str, currency: str) -> float:
    """
    When a European retailer's structured data states a B2B net price (valueAddedTaxIncluded=false),
    resolves the genuine consumer-facing gross price (including VAT).
    First checks framework hydration state (Nuxt, Next.js, Redux) for grossUnitPrice,
    then applies authoritative jurisdictional statutory VAT.
    """
    if not net_price or net_price <= 0:
        return net_price

    if html:
        # 1. Search for Nuxt/Vue hydration state pair:
        # e.g., 1012.61,{"grossUnitPrice":...},1205.01
        m_nuxt = re.search(rf'{re.escape(str(net_price))}\s*,\s*\{{[^}}]*\"grossUnitPrice\"[^}}]*\}}\s*,\s*(\d+(?:\.\d+)?)', html)
        if m_nuxt:
            try:
                gp = float(m_nuxt.group(1))
                if gp > net_price and gp <= net_price * 1.35:
                    logger.info(f"[VAT Resolver] Resolved Nuxt grossUnitPrice {gp} from net {net_price}")
                    # If within 2 cents of a round number (.00 or .99), round cleanly
                    if abs(gp - round(gp)) <= 0.02:
                        return float(round(gp, 2))
                    return round(gp, 2)
            except Exception:
                pass

        # 2. Search for explicit gross price keys near net_price
        for m_key in re.finditer(r'[\"\\\'](?:grossUnitPrice|grossTotalPrice|priceWithTax|price_incl_tax)[\"\\\']\s*:\s*(\d+(?:\.\d+)?)', html):
            try:
                gp = float(m_key.group(1))
                if gp > net_price and gp <= net_price * 1.35:
                    logger.info(f"[VAT Resolver] Resolved gross price {gp} from key near net {net_price}")
                    if abs(gp - round(gp)) <= 0.02:
                        return float(round(gp, 2))
                    return round(gp, 2)
            except Exception:
                pass

        # 3. Check if page explicitly states vatPercentage (e.g. "vatPercentage": 19)
        vat_m = re.search(r'[\"\\\']vatPercentage[\"\\\']\s*:\s*(\d+)', html)
        if vat_m:
            try:
                rate = float(vat_m.group(1)) / 100.0
                calc = _snap_retail_cents(round(net_price * (1.0 + rate), 2))
                logger.info(f"[VAT Resolver] Applied page vatPercentage {vat_m.group(1)}%: {net_price} -> {calc}")
                return calc
            except Exception:
                pass

    # 4. Fallback to statutory VAT rate by domain TLD or currency
    dom = (domain or "").lower()
    rate = None
    for tld, r in VAT_RATES.items():
        if dom.endswith("." + tld):
            rate = r
            break

    if rate is None and currency.upper() == "EUR":
        rate = 0.19  # Standard default European VAT

    if rate is not None:
        calc = _snap_retail_cents(round(net_price * (1.0 + rate), 2))
        logger.info(f"[VAT Resolver] Applied country statutory VAT {rate*100}% for {dom}: {net_price} -> {calc}")
        return calc

    return net_price
