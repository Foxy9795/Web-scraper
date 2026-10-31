"""
Vetting and cleansing engine for pinned product pages.
Removes non-product URLs, category listings, editorial/corporate pages, and invalid URLs.
Ensures every URL is a genuine Product Detail Page (PDP).
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from app.services.store_registry import is_genuine_product_pdp_url
from measure_store_coverage import non_product_url_reason

_NON_PRODUCT_SUBDOMAINS = frozenset({
    "promo", "promos", "promotion", "promotions", "topics", "stores", "blog", "news", "help", "support", "community", "forum", "events", "magazine",
    "press", "careers", "investors", "click", "links", "email", "mail", "track", "tracking", "go", "redirect",
    "helpdesk", "helpcenter", "customerservice", "selfservice", "corporate",
    "local", "locations", "locator", "storelocator", "coop-ext",
    "media", "img", "images", "static", "assets", "cdn",
})

_JUNK_PATH_RE = re.compile(
    r"(?:^|/)(?:store-?locator|stores?|find-a-store|locations?|dealers?|gift-?cards?|e-?gift|giftcard|help|support|faq|about|contact|careers|blog|news|stories|"
    r"articles?|guides?|buying-guide|sitemap|returns?|shipping|privacy|terms|login|signin|register|account|cart|checkout|wishlist|compare|affiliate|press|"
    r"assistance|customer-service|how-to|inspiration|lookbook|brands?|designers?|deals|sale|outlet|l|vc|cat|universal-link|cdn-cgi|challenge-platform|marketplace|seller|sellers|emailpopup|onlineinvoices|invoices?|"
    r"board-of-directors|board|directors|gold-rate|tax-free|finance|financing|rewards|app-site-association|not-found|knowledge|dia-chi|recetas?|receitas?|"
    r"rezepte|oppskrifter|sivu|kundeservice|kundservice|service|ajankohtaista|samfelagsabyrgd|ettevottest|kontaktai|rekvizitai|naradie|centrul-de-ajutor|"
    r"khuyen-mai|promo|promotions|akcija|asortiman|popis-za-kupovinu|zonen|zone|zones|catalogue|hall-of-fame|history|investors?|esg|sustainability|"
    r"terms-and-conditions|privacy-policy|contact-us|our-story|who-we-are|delivery-and-returns|track-your-order|help-and-support)(?:/|\.|$)"
    r"|gutschein|geschenk|cadeaubon|carte-?cadeau|tarjeta-?regalo|regalo|voucher",
    re.I,
)

TRACKING_PARAMS = {
    "srsltid", "gclid", "gclsrc", "dclid", "fbclid", "msclkid", "yclid", "mc_cid", "mc_eid",
    "igshid", "_ga", "_gl", "ref", "ref_", "referrer", "cmpid", "cm_mmc", "cm_sp", "affid",
    "affiliate", "aff", "irclickid", "ranmid", "raneaid", "ransiteid", "cjevent", "cjdata",
    "awc", "promo_id", "campaign", "emid", "apid", "cmt", "lan", "d_id", "uls_trackid",
    "tracking_id", "pdp_filters", "search_layout", "storeid", "landing", "forceinapp", "from",
}
TRACKING_PREFIXES = ("utm_", "pd_rd_", "pf_rd_", "mkt_", "ga_", "wt.", "adobe_", "matt_", "cq_", "reco_", "polycard", "cm_")

def clean_url(url: str) -> str:
    try:
        p = urlparse(url.strip())
        keep = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)]
        return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(keep), ""))
    except Exception:
        return url.strip()

def is_strictly_valid_pdp(url: str, domain: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    try:
        parsed = urlparse(url)
        u_host = (parsed.hostname or "").lower().removeprefix("www.")
        base = domain.split("/")[0].lower().removeprefix("www.")
        if not (u_host == base or u_host.endswith("." + base)):
            return False
        if u_host != base:
            sub = u_host.removesuffix("." + base)
            if sub in _NON_PRODUCT_SUBDOMAINS:
                return False
            # Check any dot-separated parts in sub
            if any(p in _NON_PRODUCT_SUBDOMAINS for p in sub.split(".")):
                return False
        
        path = parsed.path.lower()
        if _JUNK_PATH_RE.search(path):
            return False
        if non_product_url_reason(url, "https://" + u_host):
            return False
        if not is_genuine_product_pdp_url(url):
            return False
        
        # Additional checks: must not be an image/asset/video
        if path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js", ".json", ".xml", ".pdf", ".mp4", ".lottie")):
            return False

        # Positive evidence of product page
        segments = [s for s in path.strip("/").split("/") if s]
        if not segments:
            return False
        
        # Standard positive product markers
        product_markers = {"products", "product", "p", "dp", "item", "goods", "pd", "ip", "itm", "detail", "buy", "shop"}
        has_marker = any(s in product_markers for s in segments)
        has_id = bool(re.search(r"\d{4,}", path))
        is_shopify_or_slug = len(segments) >= 2 and segments[-2] in ("products", "product", "item", "p", "dp")
        has_sku = bool(re.search(r"(?:sku|pid|item_id|product_id)=\w+", parsed.query, re.I))

        # Accept if it has a marker, an id, or valid shopify slug
        if has_marker or has_id or is_shopify_or_slug or has_sku:
            return True

        # If it's a long slug, verify it's not a generic listing
        if len(segments) >= 1 and segments[-1].count("-") >= 2:
            return True

        return False
    except Exception:
        return False

def main():
    repo = BACKEND.parent
    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins = json.loads(pins_file.read_text(encoding="utf-8"))
    targets_data = json.loads((repo / "docs" / "store_research" / "targets_2000.json").read_text(encoding="utf-8"))
    stores = targets_data["stores"]

    cleaned_pins = {}
    removed_urls = 0
    clean_target_hits = 0

    for domain, urls in pins.items():
        ulist = urls if isinstance(urls, list) else [urls]
        valid_list = []
        for u in ulist:
            cu = clean_url(u)
            if is_strictly_valid_pdp(cu, domain):
                if cu not in valid_list:
                    valid_list.append(cu)
            else:
                removed_urls += 1
        if valid_list:
            cleaned_pins[domain] = valid_list

    for s in stores:
        d = s["domain"]
        if d in cleaned_pins and cleaned_pins[d]:
            clean_target_hits += 1

    print(f"Total domains originally in pins: {len(pins)}")
    print(f"Removed invalid/junk URLs: {removed_urls}")
    print(f"Total domains with strictly verified pins: {len(cleaned_pins)}")
    print(f"Total 2000 targets strictly pinned: {clean_target_hits} / {len(stores)} ({100 * clean_target_hits // len(stores)}%)")

    # Backup original before overwriting
    backup_path = repo / "docs" / "coverage" / "pinned_pages.pre_strict_vetting.json"
    backup_path.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")
    pins_file.write_text(json.dumps(cleaned_pins, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved strictly vetted pins to {pins_file.name} (backup at {backup_path.name})")

if __name__ == "__main__":
    main()
