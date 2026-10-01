import functools
import logging
import re
import socket
import ipaddress
import urllib.parse
from urllib.parse import urlparse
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
    r"[-_/.](?:logo|logos)[-_/.]",
    r"logo\.(?:png|jpe?g|webp|gif)",
    r"[-_]logo\b",
    r"\blogo[-_]",
    r"/logo",
    r"logo/",
    r"[-_/.](?:icon|icons)[-_/.]",
    r"icon\.(?:png|jpe?g|webp|gif)",
    r"[-_/.](?:badge|badges)[-_/.]",
    r"[-_/.](?:banner|banners)[-_/.]",
    r"[-_/.](?:avatar|avatars)[-_/.]",
    r"favicon",
    r"sprite",
    r"blank\.gif",
    r"1x1",
    r"placeholder",
    r"\.svg(\?|$)",
    r"og-image-(?:logo|generic|default)",
    r"default[-_]image",
    r"no[-_]image",
    r"minithumb",
    r"t_Thumbnail",
    r"/free-logo/",
    r"brand[-_]logo",
]

# Allowlisted e-commerce image CDN domain keywords (fast-path allowlist)
ALLOWED_IMAGE_CDN_PATTERNS = [
    "amazon.com", "media-amazon.com", "ssl-images-amazon.com",
    "walmartimages.com", "bbystatic.com", "scene7.com", "targetimg.com",
    "target.scene7.com", "neweggimages.com", "bhphotovideo.com",
    "nike.com", "nikecdn.com", "static.nike.com",
    "flixcart.com", "rukminim", "croma.com", "reliancedigital.in",
    "myntassets.com", "ajio.com", "shopify.com", "cdn.shopify.com",
    "cloudinary.com", "imgix.net", "akamaihd.net", "fastly.net",
    "costco.com", "samsclub.com", "ebayimg.com", "sephora.com"
]


def is_allowlisted_image_cdn(url: str) -> bool:
    """Checks if the URL's domain matches known verified e-commerce retailer image CDNs."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url.strip())
        hostname = (parsed.hostname or "").lower()
        return any(pattern in hostname for pattern in ALLOWED_IMAGE_CDN_PATTERNS)
    except Exception:
        return False


@functools.lru_cache(maxsize=2048)
def _is_safe_host_cached(host_lower: str) -> bool:
    """
    LRU-cached host validation to prevent repeated synchronous DNS lookups.
    """
    # Reject obvious localhost / metadata / internal hostnames
    if host_lower in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "metadata.google.internal", "instance-data"):
        return False

    # Reject internal / private TLDs
    parts = host_lower.split(".")
    if len(parts) == 1:
        return False
    tld = parts[-1]
    if tld in ("local", "internal", "lan", "home", "arpa", "corp", "localhost"):
        return False

    # Check if direct IP address
    try:
        ip = ipaddress.ip_address(host_lower)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
        if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("169.254.0.0/16"):
            return False
        return True
    except ValueError:
        pass

    # Resolve hostname via DNS
    try:
        addr_info = socket.getaddrinfo(host_lower, None)
        if addr_info:
            for entry in addr_info:
                sockaddr = entry[4]
                ip_str = sockaddr[0]
                ip = ipaddress.ip_address(ip_str)
                if (
                    ip.is_private
                    or ip.is_loopback
                    or ip.is_link_local
                    or ip.is_reserved
                    or ip.is_multicast
                    or ip.is_unspecified
                ):
                    logger.warning(f"[SSRF Guard] Blocked SSRF attempt to non-public IP: {ip_str} for host: {host_lower}")
                    return False
                if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("169.254.0.0/16"):
                    return False
                if isinstance(ip, ipaddress.IPv6Address) and (ip in ipaddress.ip_network("fc00::/7") or ip in ipaddress.ip_network("fe80::/10")):
                    return False
    except socket.gaierror:
        # If DNS resolution fails (e.g. mock test URLs or offline), ensure it doesn't match private patterns
        if host_lower in ("localhost", "127.0.0.1", "0.0.0.0", "169.254.169.254"):
            return False

    return True


def is_safe_url_host(url: str) -> bool:
    """
    Validates that a URL resolves only to public, non-private, non-reserved IP addresses.
    Rejects loopback (127.0.0.0/8, ::1), private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16),
    link-local & AWS/GCP cloud metadata (169.254.0.0/16), multicast, and IPv6 unique local (fc00::/7).
    """
    if not url or not isinstance(url, str):
        return False
    try:
        url_clean = url.strip()
        if url_clean.startswith("//"):
            url_clean = "https:" + url_clean
        parsed = urlparse(url_clean)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = parsed.hostname
        if not hostname:
            return False

        host_lower = hostname.lower().strip("[]")
        return _is_safe_host_cached(host_lower)
    except Exception as e:
        logger.debug(f"[SSRF Guard] Host resolution failed for {url}: {e}")
        return False


def is_valid_product_image_url(url: str) -> bool:
    """
    Checks if an image URL complies with PriceHound Founding Rule 1 and SSRF restrictions.
    """
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith("http"):
        return False

    # SSRF & IP safety check
    if not is_safe_url_host(url):
        return False

    url_lower = url.lower()

    # Reject forbidden stock photo domains
    if any(stock in url_lower for stock in FORBIDDEN_STOCK_DOMAINS):
        return False

    # Reject logos, icons, SVGs
    if any(re.search(pat, url_lower) for pat in REJECT_PATTERNS):
        return False

    return True


def upgrade_cdn_image_url(url: str) -> str:
    """
    Transforms low-resolution CDN thumbnail URLs into full studio-resolution photographs.
    Specifically handles Amazon and major retailer CDN modifier patterns.
    """
    if not url:
        return ""

    clean_url = url.strip()
    if clean_url.startswith("//"):
        clean_url = "https:" + clean_url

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




    # CDW minithumb upgrade to high-res master
    if "cdw.com" in clean_url or "cdw" in clean_url:
        clean_url = re.sub(r"\?\$product_minithumb\$", "?$product_large$", clean_url)

    # Timberland / VF Corp CDN thumbnail upgrade
    if "timberland.com" in clean_url or "assets.timberland.com" in clean_url:
        clean_url = re.sub(r"/images/t_Thumbnail/", "/images/t_ProductImage/", clean_url)

    # B&H Photo thumbnail upgrade
    if "bhphotovideo.com" in clean_url:
        clean_url = re.sub(r"/(?:images/smallimages|images/thumbnails)/", "/images/images1000x1000/", clean_url)

    # Sephora thumbnail upgrade
    if "sephora.com" in clean_url:
        clean_url = re.sub(r"-(?:thumb|small)\.(jpg|png|webp)", "-main.$1", clean_url, flags=re.I)

    # Croma media dimension upgrade
    if "croma.com" in clean_url:
        clean_url = re.sub(r"/resize\(\d+,\d+\)/", "/resize(1000,1000)/", clean_url)

    # Shopify universal CDN high-res upgrade: '_small.', '_medium.', '_grande.' -> '_master.'
    if "cdn.shopify.com" in clean_url or "/cdn/shop/" in clean_url:
        clean_url = re.sub(r"_(?:small|medium|compact|large|grande|thumb|100x100|200x200|300x300|1024x1024|600x600)\.", "_master.", clean_url)
        clean_url = re.sub(r"\?v=\d+&width=\d+", "?v=1&width=1600", clean_url)

    # WooCommerce / WordPress thumbnail stripping: '-300x300.jpg' -> '.jpg'
    if re.search(r"-\d{2,4}x\d{2,4}\.(jpe?g|png|webp)", clean_url, re.I):
        clean_url = re.sub(r"-\d{2,4}x\d{2,4}\.", ".", clean_url)

    return clean_url




async def validate_image_head(url: str) -> bool:
    """
    Asynchronously checks that an image URL exists (HTTP 200) and returns an image content-type,
    with strict multi-hop SSRF validation and redirect loop protection.
    """
    clean_url = upgrade_cdn_image_url(url.strip()) if url else ""
    if not clean_url or not is_valid_product_image_url(clean_url) or not is_safe_url_host(clean_url):
        return False

    try:
        current_target = clean_url
        redirect_count = 0
        max_redirects = 3
        fetch_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }

        async with httpx.AsyncClient(timeout=4.0, follow_redirects=False) as client:
            while True:
                if not is_safe_url_host(current_target) or not is_valid_product_image_url(current_target):
                    return False

                resp = await client.head(current_target, headers=fetch_headers)

                # Safe 3xx redirect handling
                if resp.status_code in (301, 302, 303, 307, 308):
                    redirect_count += 1
                    if redirect_count > max_redirects:
                        return False
                    loc = resp.headers.get("location")
                    if not loc:
                        return False
                    current_target = urllib.parse.urljoin(current_target, loc)
                    continue

                if resp.status_code == 200:
                    content_type = resp.headers.get("content-type", "").lower()
                    return "image" in content_type and "svg" not in content_type

                # Some CDNs reject HEAD requests (403/405); fallback to small range GET
                if resp.status_code in [403, 405]:
                    get_resp = await client.get(current_target, headers={**fetch_headers, "Range": "bytes=0-1024"})
                    if get_resp.status_code in (301, 302, 303, 307, 308):
                        redirect_count += 1
                        if redirect_count > max_redirects:
                            return False
                        loc = get_resp.headers.get("location")
                        if not loc:
                            return False
                        current_target = urllib.parse.urljoin(current_target, loc)
                        continue
                    return get_resp.status_code in [200, 206]

                return False
    except Exception:
        pass
    return False


async def resolve_best_product_image(candidates: List[str]) -> Optional[str]:
    """
    Selects and validates the highest-quality authentic product photograph from a list of candidates.
    """
    ordered = expand_and_prioritize_images(candidates)
    for upgraded in ordered:
        if is_valid_product_image_url(upgraded):
            return upgraded

    return None


def expand_and_prioritize_images(candidates: List[str]) -> List[str]:
    """
    Takes candidate image URLs, upgrades them to full resolution, deduplicates,
    and intelligently re-orders them so that the primary front / hero shot appears first.
    For Newegg: detects -01.jpg / -02.jpg series and prioritizes the front product shot (-02.jpg).
    """
    if not candidates:
        return []

    upgraded_candidates = []
    seen = set()

    for c in candidates:
        if not c or not isinstance(c, str):
            continue
        up = upgrade_cdn_image_url(c)
        if is_valid_product_image_url(up) and up not in seen:
            seen.add(up)
            upgraded_candidates.append(up)

    final_list = []
    for url in upgraded_candidates:
        # Check for Newegg image sequence pattern: e.g. 19-113-793-01.jpg
        newegg_m = re.search(r"(https://c1\.neweggimages\.com/productimage/nb640/\d+-\d+-\d+-)(\d{2})\.jpg", url, re.I)
        if newegg_m:
            prefix = newegg_m.group(1)
            # -02.jpg is the front hero box shot, -03 is 3D perspective, -04 is side, -01 is back specs
            preferred_order = ["02", "03", "04", "01"]
            for idx in preferred_order:
                candidate_url = f"{prefix}{idx}.jpg"
                if candidate_url not in final_list:
                    final_list.append(candidate_url)
            continue

        if url not in final_list:
            final_list.append(url)

    return final_list

