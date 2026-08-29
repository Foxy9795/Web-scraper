import logging
import re
from typing import List, Optional
import httpx

logger = logging.getLogger("pricehound.image_resolver")

# Stock photo domains that violate Founding Rule 1
FORBIDDEN_STOCK_DOMAINS = [
    "images.unsplash.com",
    "unsplash.com",
    "placeholder.com",
    "via.placeholder.com",
    "dummyimage.com",
    "picsum.photos",
    "stock.adobe.com",
    "shutterstock.com",
    "gettyimages.com",
    "istockphoto.com"
]

# Patterns indicating logos, icons, badges or tracking pixels instead of product photos
REJECT_PATTERNS = [
    r"/logo[s]?/",
    r"/icon[s]?/",
    r"/badge[s]?/",
    r"/banner[s]?/",
    r"/avatar[s]?/",
    r"/favicon",
    r"sprite",
    r"blank\.gif",
    r"1x1",
    r"\.svg(\?|$)",
]


def upgrade_cdn_image_url(url: str) -> str:
    """
    Transforms low-resolution CDN thumbnail URLs into full studio-resolution photographs.
    Specifically handles Amazon and major retailer CDN modifier patterns.
    """
    if not url:
        return ""

    clean_url = url.strip()

    # Amazon CDN dimension stripping: '._AC_UL320_.jpg' -> '.jpg' or '._SX679_.jpg' -> '.jpg'
    if "images-amazon.com" in clean_url or "m.media-amazon.com" in clean_url or "ssl-images-amazon.com" in clean_url:
        clean_url = re.sub(r"\._[A-Z0-9_,-]+_\.", ".", clean_url)

    # Walmart CDN dimension stripping
    if "walmartimages.com" in clean_url:
        clean_url = re.sub(r"\?odnHeight=\d+&odnWidth=\d+", "?odnHeight=1000&odnWidth=1000", clean_url)

    # Flipkart CDN dimension upgrade
    if "rukminim" in clean_url or "flixcart.com" in clean_url:
        clean_url = re.sub(r"/image/\d+/\d+/", "/image/832/832/", clean_url)

    # Nykaa / Nike India CDN dimension stripping: 'tr:h-400,w-300,cm-pad_resize/' -> ''
    if "nykaa.com" in clean_url or "nykdesignstudio" in clean_url:
        clean_url = re.sub(r"tr:[^/]+/", "", clean_url)

    # Nike Global CDN dimension upgrade
    if "static.nike.com" in clean_url:
        clean_url = re.sub(r"/t_[A-Za-z0-9_-]+/", "/t_PDP_1728_v1/", clean_url)
        clean_url = re.sub(r"/(?:w_\d+,c_limit|w_\d+|c_limit)/", "/t_PDP_1728_v1/", clean_url)

    # Myntra CDN dimension upgrade
    if "myntassets.com" in clean_url:
        clean_url = re.sub(r"/h_\d+,q_\d+,w_\d+/", "/h_1440,q_90,w_1080/", clean_url)

    # Best Buy CDN dimension upgrade: pisces.bbystatic.com
    if "bbystatic.com" in clean_url:
        clean_url = re.sub(r";maxHeight=\d+;maxWidth=\d+", ";maxHeight=1200;maxWidth=1200", clean_url)
        clean_url = re.sub(r"\?maxHeight=\d+&maxWidth=\d+", "?maxHeight=1200&maxWidth=1200", clean_url)

    # Target Scene7 CDN upgrade
    if "scene7.com" in clean_url or "targetimg" in clean_url:
        clean_url = re.sub(r"hei=\d+", "hei=1200", clean_url)
        clean_url = re.sub(r"wid=\d+", "wid=1200", clean_url)

    # Newegg image compression upgrade: '/productimage/nb640/' is standard high-res on Newegg
    if "neweggimages.com" in clean_url:
        if "/productimage/nb640/" not in clean_url:
            clean_url = re.sub(r"/(?:ProductImageCompressAll\d*|ProductImage\d*|ProductImage|productimage(?:/nb\d+)?)/", "/productimage/nb640/", clean_url, flags=re.I)




    # Croma media dimension upgrade
    if "croma.com" in clean_url:
        clean_url = re.sub(r"/resize\(\d+,\d+\)/", "/resize(1000,1000)/", clean_url)

    # Shopify universal CDN high-res upgrade: '_small.', '_medium.', '_grande.' -> '_master.'
    if "cdn.shopify.com" in clean_url or "/cdn/shop/" in clean_url:
        clean_url = re.sub(r"_(?:small|medium|compact|large|grande|1024x1024|600x600)\.", "_master.", clean_url)
        clean_url = re.sub(r"\?v=\d+&width=\d+", "?v=1&width=1600", clean_url)

    # WooCommerce / WordPress thumbnail stripping: '-300x300.jpg' -> '.jpg'
    if re.search(r"-\d{2,4}x\d{2,4}\.(jpe?g|png|webp)", clean_url, re.I):
        clean_url = re.sub(r"-\d{2,4}x\d{2,4}\.", ".", clean_url)

    return clean_url



def is_valid_product_image_url(url: str) -> bool:
    """
    Checks if an image URL complies with PriceHound Founding Rule 1.
    """
    if not url or not url.startswith("http"):
        return False

    url_lower = url.lower()

    # Reject forbidden stock photo domains
    if any(stock in url_lower for stock in FORBIDDEN_STOCK_DOMAINS):
        return False

    # Reject logos, icons, SVGs
    if any(re.search(pat, url_lower) for pat in REJECT_PATTERNS):
        return False

    return True


async def validate_image_head(url: str) -> bool:
    """
    Asynchronously checks that an image URL exists (HTTP 200) and returns an image content-type.
    """
    if not is_valid_product_image_url(url):
        return False

    try:
        async with httpx.AsyncClient(timeout=4.0, follow_redirects=True) as client:
            resp = await client.head(url, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200:
                content_type = resp.headers.get("content-type", "").lower()
                return "image" in content_type and "svg" not in content_type
            # Some CDNs reject HEAD requests; fallback to small range GET
            if resp.status_code in [403, 405]:
                resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-1024"})
                return resp.status_code in [200, 206]
    except Exception:
        pass
    return False


async def resolve_best_product_image(candidates: List[str]) -> Optional[str]:
    """
    Selects and validates the highest-quality authentic product photograph from a list of candidates.
    """
    for raw_url in candidates:
        if not raw_url:
            continue
        upgraded = upgrade_cdn_image_url(raw_url)
        if is_valid_product_image_url(upgraded):
            # Prefer first valid candidate that conforms to rules
            return upgraded

    return None
