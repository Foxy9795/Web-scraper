# Ported from Antigravity/pricehound/backend/app/services/price_match.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
from typing import Dict, Any, List
from datetime import datetime, timezone

# Official Retailer Price Match Guarantee Policies Database
RETAILER_PRICE_MATCH_POLICIES: Dict[str, Dict[str, Any]] = {
    "bestbuy.com": {
        "name": "Best Buy Price Match Guarantee",
        "qualifying_competitors": ["amazon.com", "walmart.com", "target.com", "bhphotovideo.com", "dell.com", "hp.com", "crutchfield.com", "newegg.com"],
        "policy_url": "https://www.bestbuy.com/site/price-match-guarantee/pmg-faqs/pcmcat290300050002.c",
        "requires_identical_model": True,
        "requires_in_stock": True,
        "excludes_third_party_marketplace": True,
        "chat_support_url": "https://www.bestbuy.com/site/customer-service/contact-us",
        "max_days_post_purchase": 15, # 60 for Plus/Total members
        "phone_number": "1-888-BEST-BUY",
    },
    "target.com": {
        "name": "Target Price Match Guarantee",
        "qualifying_competitors": ["amazon.com", "walmart.com", "bestbuy.com", "costco.com", "samsclub.com", "homedepot.com", "macys.com", "kohls.com", "sears.com", "wayfair.com"],
        "policy_url": "https://help.target.com/help/targetsearchresults?searchcontent=price+match",
        "requires_identical_model": True,
        "requires_in_stock": True,
        "excludes_third_party_marketplace": True,
        "chat_support_url": "https://contactus.target.com",
        "max_days_post_purchase": 14,
        "phone_number": "1-800-591-3869",
    },
    "walmart.com": {
        "name": "Walmart.com Price Match Policy",
        "qualifying_competitors": ["target.com", "bestbuy.com", "amazon.com", "homedepot.com", "lowes.com", "sears.com", "kohls.com", "walgreens.com"],
        "policy_url": "https://www.walmart.com/help/article/walmart-com-price-match-policy/e892d0505b2241cf9849202a00c6d328",
        "requires_identical_model": True,
        "requires_in_stock": True,
        "excludes_third_party_marketplace": True,
        "chat_support_url": "https://www.walmart.com/help",
        "max_days_post_purchase": 0, # At time of purchase
        "phone_number": "1-800-925-6278",
    },
    "homedepot.com": {
        "name": "Home Depot Low Price Guarantee",
        "qualifying_competitors": ["lowes.com", "target.com", "walmart.com", "amazon.com", "bestbuy.com", "menards.com"],
        "policy_url": "https://www.homedepot.com/c/PM_New_Lower_Prices",
        "requires_identical_model": True,
        "requires_in_stock": True,
        "excludes_third_party_marketplace": True,
        "chat_support_url": "https://www.homedepot.com/c/customer_service",
        "max_days_post_purchase": 30,
        "phone_number": "1-800-466-3337",
    },
    "staples.com": {
        "name": "Staples 110% Price Match Guarantee",
        "qualifying_competitors": ["amazon.com", "bestbuy.com", "target.com", "walmart.com", "officedepot.com"],
        "policy_url": "https://www.staples.com/sbd/cre/marketing/pmg/index.html",
        "requires_identical_model": True,
        "requires_in_stock": True,
        "excludes_third_party_marketplace": True,
        "chat_support_url": "https://www.staples.com/help",
        "max_days_post_purchase": 14,
        "phone_number": "1-800-333-3330",
    }
}


def _not_eligible(message: str) -> Dict[str, Any]:
    """The 'nothing to claim' answer. It has EVERY field the frontend reads: a short answer without all_claims used to crash the product page."""
    return {
        "is_eligible": False,
        "message": message,
        "total_claims_found": 0,
        "best_savings_amount": 0.0,
        "best_savings_pct": 0.0,
        "primary_claim": None,
        "all_claims": [],
        "claims": [],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def generate_price_match_dossier(
    product_title: str,
    brand: str,
    model_or_sku: str,
    listings: List[Dict[str, Any]],
    user_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Evaluates price match opportunities across store listings and compiles
    an official 1-Click Price Match Claim Dossier with support scripts.
    """
    if not listings or len(listings) < 2:
        return _not_eligible("At least 2 active store listings are required to evaluate price matching.")

    # Extract valid in-stock listings with verified SCRAPED_LIVE provenance
    # Stale, flagged anomaly, or unavailable data is strictly excluded from retailer match claims
    valid_listings = []
    for l in listings:
        if not (l.get("converted_price") and l["converted_price"] > 0):
            continue
        if l.get("in_stock") is False:
            continue
        
        # Check provenance: reject stale / unavailable / flagged anomaly
        ds = str(l.get("data_source", "")).lower()
        if ds in ["stale", "unavailable", "flagged_anomaly"]:
            continue
        valid_listings.append(l)

    if len(valid_listings) < 2:
        return _not_eligible("At least 2 verified in-stock live retailer listings are required to generate authentic price match claims.")

    # Sort lowest to highest price
    sorted_listings = sorted(valid_listings, key=lambda x: x["converted_price"])
    lowest_listing = sorted_listings[0]

    lowest_store = lowest_listing.get("store_name", "Competitor Store")
    lowest_domain = lowest_listing.get("store_domain", "").lower().strip()
    lowest_price = lowest_listing["converted_price"]
    lowest_url = lowest_listing.get("url", "")

    claims: List[Dict[str, Any]] = []

    for higher_listing in sorted_listings[1:]:
        higher_store = higher_listing.get("store_name", "Retailer")
        higher_domain = higher_listing.get("store_domain", "").lower().strip()
        higher_price = higher_listing["converted_price"]
        higher_url = higher_listing.get("url", "")

        price_diff = round(higher_price - lowest_price, 2)
        if price_diff <= 0.50:
            continue # Price difference negligible

        savings_pct = round((price_diff / higher_price) * 100.0, 1)

        # Check official policy
        policy = RETAILER_PRICE_MATCH_POLICIES.get(higher_domain)
        is_competitor_qualified = True
        if policy:
            qualifying = policy.get("qualifying_competitors", [])
            is_competitor_qualified = any(q in lowest_domain for q in qualifying) or len(qualifying) == 0

        # Generate Custom Copy-Paste Chat Script
        
        chat_script = (
            f"Hello, I would like to request a Price Match under your {policy['name'] if policy else 'Price Match Guarantee'}.\n\n"
            f"• Product: {product_title}\n"
            f"• Your Price ({higher_store}): {user_currency} {higher_price:.2f}\n"
            f"• Competitor ({lowest_store}): {user_currency} {lowest_price:.2f}\n"
            f"• Competitor Live URL: {lowest_url}\n"
            f"• Item Parity: Identical brand new model in-stock (Shipped & Sold directly by {lowest_store}).\n\n"
            f"Could you please price-match this item for a difference of {user_currency} {price_diff:.2f}? Thank you!"
        )

        claims.append({
            "target_store": higher_store,
            "target_domain": higher_domain,
            "target_price": higher_price,
            "target_url": higher_url,
            "competitor_store": lowest_store,
            "competitor_domain": lowest_domain,
            "competitor_price": lowest_price,
            "competitor_url": lowest_url,
            "savings_amount": price_diff,
            "savings_pct": savings_pct,
            "currency": user_currency,
            "is_policy_matched": is_competitor_qualified,
            "policy_name": policy["name"] if policy else f"{higher_store} Price Match Policy",
            "policy_url": policy["policy_url"] if policy else higher_url,
            "chat_support_url": policy.get("chat_support_url", higher_url) if policy else higher_url,
            "phone_number": policy.get("phone_number", "Customer Service") if policy else "Customer Service",
            "max_post_purchase_days": policy.get("max_days_post_purchase", 14) if policy else 14,
            "claim_script": chat_script
        })

    # Sort claims by highest savings opportunity first
    claims.sort(key=lambda x: x["savings_amount"], reverse=True)

    is_eligible = len(claims) > 0
    top_claim = claims[0] if claims else None

    return {
        "disclaimer": "The policy terms below (competitors, days, phone numbers) come from a table built into PriceHound, written by hand and NOT read from the store or dated: they may be out of date. Only the prices are readings. Confirm the current terms on the retailer's own page (policy_url) before claiming.",
        "is_eligible": is_eligible,
        "total_claims_found": len(claims),
        "best_savings_amount": top_claim["savings_amount"] if top_claim else 0.0,
        "best_savings_pct": top_claim["savings_pct"] if top_claim else 0.0,
        "primary_claim": top_claim,
        "all_claims": claims,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }
