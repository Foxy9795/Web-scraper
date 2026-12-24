import json
import logging
import re
import socket
import ipaddress
import time
import urllib.parse
from urllib.parse import urlparse
from typing import Dict, List, Optional, Tuple
import httpx
# Lazy-loaded to avoid circular import with app.scraper.__init__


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
    "istockphoto.com",
    "vecteezy.com",
    "freepik.com",
    "ftcdn.net",
    "depositphotos.com",
    "wallpapercave.com",
    "cleanpng.com"
]

# Patterns indicating logos, icons, badges or tracking pixels instead of product photos
REJECT_PATTERNS = [
    # site furniture that is not a picture of the product: manufacturer / brand logo strips, UI icons, tracking pixels and analytics beacons
    r"/manufacturers?/|/brand-?images?/|/brands?/[^/]*\.(?:png|gif|jpe?g|webp)",
    r"[-_/](?:cart|phone|search|menu|arrow|close|star|heart|user|account|chat|wishlist|compare|truck|shipping)[-_]icons?\b",
    r"facebook\.com/tr|google-analytics\.|googletagmanager\.|doubleclick\.|/pixel\b|[?&]noscript=",
    r"promotions?\.[a-z0-9.-]+/|/promotions?/|/pcbuilder/",
    r"[-_/](?:site|store|brand|nav|header|footer|corporate|company)[-_]logos?\b",
    r"\blogos?[-_](?:header|footer|nav|mobile|dark|light|white|black|retina|small|icon)\b",
    r"/(?:site|brand|store)?logos?/",
    r"[-_/]logo\.(?:png|jpe?g|webp|gif|svg)",
    r"^logo\.(?:png|jpe?g|webp|gif|svg)",
    r"/icons?/",
    r"icon\.(?:png|jpe?g|webp|gif)",
    r"favicon",
    r"[-_/]seal[-_][a-z]+\.(?:png|gif|jpe?g|webp)",   # BBB / security seals (buydig.com/Assets/Images/seal-bbb.gif)
    r"accredit|trust[-_]?seal|security[-_]?badge|why[-_]do[-_]i[-_]need|certificate|guarantee[-_]?(?:badge|seal)",
    r"(?:social|share)[-_](?:fb|tw|pn|in|yt|ig|li|facebook|twitter|pinterest|instagram|youtube|linkedin)\b[-_]?\d*\.(?:png|gif|jpe?g|webp|svg)",
    r"logo[-_](?:tagline|color|colour|full|text)\b",
    r"sprite[-_]?sheet|/sprites?\.(?:png|jpe?g|gif|webp|svg)|/sprites?/",
    r"blank\.gif",
    r"[-_/.]1x1\.(?:gif|png|webp|jpe?g)",
    r"placeholder",
    r"\.svg(\?|$)",
    r"og-image-(?:logo|generic|default)",
    r"og-generic",
    r"og-image-electrico",
    r"image-null",
    r"/d_transparent\.gif$",
    r"close_w-[a-f0-9]+",
    # Site chrome and promo badges that real stores serve as <img> inside product containers
    r"broken[-_]?link",                                        # a store's own "image failed to load" placeholder
    r"/(?:close|wishlist|cart|search|menu|arrow)(?:[-_](?:icon|btn|button|glyph|white|black|small))?\.(?:png|jpe?g|gif|webp)(?:\?|$)",   # UI glyphs
    r"/blank\.(?:png|gif|jpe?g|webp)(?:\?|$)",
    r"/akam/\d+/",                                             # Akamai bot-manager tracking pixel (walmart.com/akam/13/pixel_...)
    r"/akam/\d+/pixel_[0-9a-f]+",
    r"walmartimages\.com/dfw/",                                # Walmart's own marketing / carrier banners, not the product's photos
    r"/promos?/",                                              # flixcart.com/www/25/25/promos/... (a 25x25 badge)
    r"/www/(?:\d{1,2}|1[01]\d|12[0-8])/(?:\d{1,2}|1[01]\d|12[0-8])/",   # CDN size path <= 128px each way: an icon, not a product photo
    r"/header/|/footer/|navigation[-_]?card|experience-fragments|mobile[-_]?menu|/megamenu/|/nav[-_]?(?:banner|icon)/",
    r"theme-image-\d+",
    r"default[-_]image",
    r"no[-_]image",
    r"minithumb",
    r"t_Thumbnail",
    r"/free-logo/",
    r"brand[-_]logo",
    r"/internalised/",                                         # Flipkart spec icons ("original-processor-borderless", "ssd-storage-borderless")
    r"-borderless\b",
    r"prod-fk-cms-brand-images",
    r"/fk-p-flap/",
    # back-of-pack panels are not the product's front shot (guarded so a brand called "Optimum Nutrition" is not rejected)
    r"nutrition[-_ ]?(?:facts?|label|panel|info)|supplement[-_ ]?(?:facts?|panel|label)|(?<![a-z])facts[-_ ]?(?:panel|label)",
    r"/nutrition(?:[-_]?\d{1,2})?\.(?:png|jpe?g|webp|gif)",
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


def _is_public_ip(ip) -> bool:
    """
    True only for globally routable addresses. `is_global` also rejects ranges the individual
    is_private/is_loopback flags miss (e.g. CGNAT 100.64.0.0/10, benchmarking, documentation nets),
    and IPv4-mapped / IPv4-compatible / NAT64 IPv6 addresses are unwrapped first.
    """
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    elif ip.version == 6:
        raw = int(ip)
        # IPv4-compatible IPv6 (::/96, e.g. ::127.0.0.1) or NAT64 well-known prefix (64:ff9b::/96)
        if (raw >> 32) in (0, 0x0064FF9B0000000000000000):
            ip = ipaddress.IPv4Address(raw & 0xFFFFFFFF)
    return bool(ip.is_global) and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified
    )


_HOST_SAFETY_TTL_SECONDS = 300.0
_HOST_SAFETY_MAX_ENTRIES = 2048
_HOST_SAFETY_CACHE: Dict[str, Tuple[float, bool]] = {}


def _is_safe_host_cached(host_lower: str) -> bool:
    """
    Host validation cached for a few minutes (not for the process lifetime) so repeated checks do
    not re-run a blocking DNS lookup, yet a host whose DNS later changes is re-evaluated.
    """
    now = time.monotonic()
    hit = _HOST_SAFETY_CACHE.get(host_lower)
    if hit and hit[0] > now:
        return hit[1]
    verdict = _evaluate_host_safety(host_lower)
    if len(_HOST_SAFETY_CACHE) >= _HOST_SAFETY_MAX_ENTRIES:
        _HOST_SAFETY_CACHE.clear()
    _HOST_SAFETY_CACHE[host_lower] = (now + _HOST_SAFETY_TTL_SECONDS, verdict)
    return verdict


def _evaluate_host_safety(host_lower: str) -> bool:
    """Uncached host validation (may perform a blocking DNS lookup)."""
    host_lower = (host_lower or "").strip().rstrip(".")
    if not host_lower:
        return False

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

    # Reject non-canonical IPv4 notations (octal e.g. 0177.0.0.1, hex e.g. 0x7f.0.0.1, or shortened dotted forms)
    if all(re.fullmatch(r"(?:0[xX][0-9a-fA-F]+|0[0-7]+|\d+)", p) for p in parts):
        try:
            ip = ipaddress.ip_address(host_lower)
            return _is_public_ip(ip)
        except ValueError:
            return False

    # Check if direct IP address
    try:
        ip = ipaddress.ip_address(host_lower)
        return _is_public_ip(ip)
    except ValueError:
        pass

    # Resolve hostname via DNS
    try:
        addr_info = socket.getaddrinfo(host_lower, None)
        if addr_info:
            for entry in addr_info:
                sockaddr = entry[4]
                ip_str = sockaddr[0].split("%")[0]  # strip IPv6 zone id
                ip = ipaddress.ip_address(ip_str)
                if not _is_public_ip(ip):
                    logger.warning(f"[SSRF Guard] Blocked SSRF attempt to non-public IP: {ip_str} for host: {host_lower}")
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

        host_lower = hostname.lower().strip("[]").rstrip(".")
        return _is_safe_host_cached(host_lower)
    except Exception as e:
        logger.debug(f"[SSRF Guard] Host resolution failed for {url}: {e}")
        return False


async def is_safe_url_host_async(url: str) -> bool:
    """
    Non-blocking variant of is_safe_url_host: fresh cache hits answer immediately, otherwise the
    (possibly slow) DNS lookup runs in a worker thread so the event loop is never stalled.
    """
    import asyncio
    try:
        host = (urlparse((url or "").strip()).hostname or "").lower().strip("[]").rstrip(".")
    except Exception:
        return False
    hit = _HOST_SAFETY_CACHE.get(host)
    if hit and hit[0] > time.monotonic() and (url or "").strip().lower().startswith(("http://", "https://")):
        return hit[1]
    return await asyncio.to_thread(is_safe_url_host, url)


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


def normalize_product_image_url(raw_url: object, page_url: str) -> Optional[str]:
    """Resolve relative/protocol-relative/lazy image URLs against a product page; data: URLs are rejected."""
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    raw_url = raw_url.strip().replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/")
    raw_url = raw_url.split("#", 1)[0].strip()
    if not raw_url:
        return None
    candidate = "https:" + raw_url if raw_url.startswith("//") else urllib.parse.urljoin(page_url, raw_url)
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme not in ("http", "https"):
        return None
    if parsed.fragment:
        candidate = urllib.parse.urlunparse(parsed._replace(fragment=""))
    cand_parts, page_parts = urllib.parse.urlparse(candidate), urllib.parse.urlparse(page_url or "")
    if cand_parts.netloc == page_parts.netloc and cand_parts.path.rstrip("/") == page_parts.path.rstrip("/"):
        return None   # an <img src> that resolves to the page itself (src="", "#", "?") is not an image
    return upgrade_cdn_image_url(candidate)


_SRCSET_SPLIT_RE = re.compile(
    r"(?<=\d[wx])\s*,\s*|,\s+(?=(?:https?:|//|/|data:)|[^,\s]+\s+\d+(?:\.\d+)?[wx])"
)


def _srcset_urls(srcset: object) -> List[str]:
    """Return srcset URLs with the largest declared width/density first, preserving comma-containing CDN paths."""
    if not isinstance(srcset, str) or not srcset.strip():
        return []
    ranked = []
    for entry in _SRCSET_SPLIT_RE.split(srcset.strip()):
        parts = entry.strip().split()
        if not parts or parts[0].startswith("data:"):
            continue
        descriptor = parts[1] if len(parts) > 1 else "1x"
        match = re.fullmatch(r"([\d.]+)(w|x)", descriptor)
        rank = float(match.group(1)) if match else 1.0
        ranked.append((rank, parts[0]))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [url for _, url in ranked]


_GALLERY_SELECTORS = (
    "img[itemprop='image'], img[data-zoom-image], img[data-large_image], img[data-full-size-image-url], "
    "img[data-large-img], [data-testid*='product'] img, [data-testid*='gallery'] img, "
    "[class*='product'] img, [class*='gallery'] img, [class*='media'] img"
)


_SIZE_PARAMS = frozenset({"q", "w", "h", "wid", "hei", "width", "height", "fmt", "format", "quality", "qlt", "resize", "size", "dpr", "fit", "crop", "auto", "v", "ver", "version"})


def image_identity_key(url: str) -> str:
    """The picture a URL names, whatever size or quality it asks for: Flipkart serves each photo twice (`?q=60` for 1x, `?q=80` for 2x), Amazon encodes the size
    in the file name (`._AC_SL1500_.`), CDNs put it in a path segment. Two URLs with the same key are the same photo."""
    try:
        parsed = urllib.parse.urlparse(url or "")
    except ValueError:
        return url or ""
    host = (parsed.hostname or "").lower()
    if host in ("s7.vitaminshoppe.com", "s7d2.scene7.com"):
        host = "scene7"
    elif re.search(r"(?:^|\.)rukminim\d*\.flixcart\.com$|(?:^|\.)flixcart\.com$", host):
        host = "flixcart"
    elif host.endswith("media-amazon.com") or host.endswith("ssl-images-amazon.com"):
        host = "amazon"
    path = urllib.parse.unquote(parsed.path or "")
    path = re.sub(r"\._[A-Za-z0-9,_\-]+_\.", ".", path)                  # Amazon size/crop modifiers
    path = re.sub(r"/image/\d+/\d+/", "/image/", path)                    # Flipkart size segment
    path = re.sub(r"/nb\d+/", "/nb/", path)                                # Newegg size folder
    path = re.sub(r"[-_]\d{2,4}x\d{2,4}(?=\.[a-z]+$)", "", path, flags=re.I)  # name-300x300.jpg
    path = re.sub(r"/(?:w|h|c|q)_[a-z0-9_,.:-]+(?=/)", "", path, flags=re.I)  # cloudinary-style transforms
    kept = sorted(
        (k, v) for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in _SIZE_PARAMS and not k.startswith("$")
    )
    return f"{host}{path.lower()}?{urllib.parse.urlencode(kept)}" if kept else f"{host}{path.lower()}"


def _size_hint(url: str) -> int:
    """A rough size/quality hint to prefer the larger of two URLs for one picture."""
    text = urllib.parse.unquote(url or "")
    parsed = urllib.parse.urlparse(text)
    numbers = [int(n) for n in re.findall(r"(?<![0-9])(\d{2,4})(?![0-9])", parsed.path)]
    query = dict(urllib.parse.parse_qsl(parsed.query))
    quality = int(query["q"]) if query.get("q", "").isdigit() else 0
    return (max(numbers) if numbers else 0) * 1000 + quality


def dedupe_images(urls: List[str]) -> List[str]:
    """Keeps one URL per picture (the larger-looking one), in first-seen order."""
    order: List[str] = []
    chosen: Dict[str, str] = {}
    for u in urls:
        if not u or not isinstance(u, str):
            continue
        key = image_identity_key(u)
        if key not in chosen:
            chosen[key] = u
            order.append(key)
        elif _size_hint(u) > _size_hint(chosen[key]):
            chosen[key] = u
    return [chosen[k] for k in order]


def extract_product_image_candidates(soup, page_url: str, limit: int = 24) -> List[str]:
    """
    Collect likely product photos from page metadata and common lazy-loaded image markup.
    Metadata (og:image etc.) is listed first, then gallery/hero images (full-resolution and
    lazy attributes preferred over the often tiny placeholder in `src`, srcset largest-first).
    """
    candidates: List[str] = []
    seen = set()

    def add(raw_url: object) -> None:
        if len(candidates) >= limit:
            return
        normalized = normalize_product_image_url(raw_url, page_url)
        if normalized and is_valid_product_image_url(normalized):
            key = image_identity_key(normalized)
            if key in seen:
                return
            seen.add(key)
            candidates.append(normalized)

    for selector, attribute in (
        ("meta[property='og:image']", "content"),
        ("meta[name='twitter:image']", "content"),
        ("meta[property='og:image:secure_url']", "content"),
        ("link[rel='image_src']", "href"),
        ("[itemprop='image']", "content"),
    ):
        for element in soup.select(selector)[:3]:
            add(element.get(attribute))

    _DISQUALIFIED_CONTAINERS = (
        "header, footer, nav, aside, "
        "[id*='sims-'], [id*='similar'], [id*='recommend'], "
        "[class*='related'], [class*='recommend'], [class*='upsell'], [class*='cross-sell'], "
        "[data-testid*='recommend'], [data-testid*='similar']"
    )
    disqualified_ids = {
        id(el)
        for container in soup.select(_DISQUALIFIED_CONTAINERS)
        for el in container.find_all(["img", "source"])
    }

    def _collect_from_element(element) -> None:
        for attribute in ("data-zoom-image", "data-full-size-image-url", "data-large-img", "data-large_image",
                          "data-original", "data-lazy-src", "data-src"):
            add(element.get(attribute))
        for attribute in ("data-srcset", "srcset"):
            for candidate in _srcset_urls(element.get(attribute)):
                add(candidate)
        add(element.get("src"))
        style_attr = element.get("style")
        if isinstance(style_attr, str) and "url(" in style_attr:
            for bg_match in re.findall(r"url\(\s*['\"]?([^'\")\s]+)['\"]?\s*\)", style_attr):
                add(bg_match)

    preferred_raw = [el for el in soup.select(_GALLERY_SELECTORS) if id(el) not in disqualified_ids]
    preferred = []
    for el in preferred_raw:
        if el.parent and getattr(el.parent, "name", None) == "picture":
            preferred.extend(s for s in el.parent.find_all("source") if id(s) not in disqualified_ids)
        preferred.append(el)
    preferred_ids = {id(element) for element in preferred}
    ordered_elements = preferred + [
        el for el in soup.find_all(["img", "source"])
        if id(el) not in preferred_ids and id(el) not in disqualified_ids
    ]
    for element in ordered_elements:
        _collect_from_element(element)
        if len(candidates) >= limit:
            break
    return rank_image_candidates(candidates, page_url)


_AMAZON_GALLERY_RE = re.compile(
    r"""['"]colorImages['"]\s*:\s*\{\s*['"]initial['"]\s*:\s*(?:A\.\$\.parseJSON\(\s*'(?P<js>(?:[^'\\]|\\.)*)'\s*\)|(?=\[))"""
)
_AMAZON_HOST_RE = re.compile(r"(^|\.)amazon\.(com|co\.[a-z]{2}|com\.[a-z]{2}|[a-z]{2})$", re.I)


def is_amazon_host(page_url: str) -> bool:
    return bool(_AMAZON_HOST_RE.search((urllib.parse.urlparse(page_url or "").hostname or "")))


def extract_amazon_gallery(html: str, limit: int = 24) -> List[str]:
    """
    The photo gallery of the Amazon product page the HTML belongs to, best resolution first, in the page's own order.
    Amazon ships it in an inline script: `colorImages: {initial: [{hiRes, large, ...}, ...]}` - that list is the gallery of the SELECTED variant only
    (other colours live elsewhere and are deliberately not read). Returns [] when the page has no such block (unchanged behaviour for every other page).
    """
    if not isinstance(html, str) or "colorImages" not in html:
        return []
    match = _AMAZON_GALLERY_RE.search(html)
    if not match:
        return []
    try:
        if match.group("js") is not None:   # JSON held in a single-quoted JS string: A.$.parseJSON('[...]')
            items = json.loads(match.group("js").replace("\\'", "'"))
        else:
            items, _ = json.JSONDecoder().raw_decode(html, match.end())
    except ValueError:
        return []
    urls: List[str] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        raw = item.get("hiRes") or item.get("large")
        if not isinstance(raw, str):
            continue
        cleaned = upgrade_cdn_image_url(raw)
        if cleaned and cleaned not in urls and is_valid_product_image_url(cleaned):
            urls.append(cleaned)
        if len(urls) >= limit:
            break
    return urls


def merge_gallery(data_image_url: Optional[str], candidates: List[str], gallery: List[str]) -> List[str]:
    """The store's own gallery first (page order), then the parser's main image, then whatever else was collected: the gallery's first picture is the store's main picture."""
    if not gallery:
        return candidates
    merged: List[str] = []
    # the store's own first gallery picture is its main picture (a CPU's front); the parser's image_url used to jump ahead of it and could be the back of the box
    for url in gallery + ([data_image_url] if data_image_url else []) + list(candidates or []):
        cleaned = upgrade_cdn_image_url(url) if url else ""
        if cleaned:
            merged.append(cleaned)
    return dedupe_images(merged)


_WEAK_IMAGE_HINTS = re.compile(r"banner|promotions?\.|/brandimage/|/brand/|logo|campaign|homepage|static-pages|teaser|carousel|combo-offers|vs-plus|installation|sprite|badge|payment|\bad[s_-]"
                              r"|(?<![a-z])(?:nutrition|facts|label|back|specs?|ingredients?|barcode|swatch)(?![a-z])", re.I)
_FRONT_IMAGE_HINTS = re.compile(r"(?<![a-z])(?:front|hero|main|primary)(?![a-z])", re.I)
_PRODUCT_IMAGE_HINTS = re.compile(r"/media/catalog/product/|/catalog/product/|/products?/|/images/I/|/image/\d+/\d+/|/productimage/|/pdp/|/p/\d|/dp/|/s/files/", re.I)


_FAMILY_RE = re.compile(r"^(?P<stem>.+?)[-_](?P<n>\d{1,2})$")


def _family(url: str):
    """(host, stem, number) for an image named like `19-113-793-03.png` / `product_2.jpg`: the shots of one product share the stem and differ in the number."""
    parsed = urllib.parse.urlparse(url)
    name = urllib.parse.unquote(parsed.path).rsplit("/", 1)[-1].rsplit(".", 1)[0]
    m = _FAMILY_RE.match(name)
    return (parsed.netloc.lower(), m.group("stem").lower(), int(m.group("n"))) if m else None


_INFOGRAPHIC_HINTS = re.compile(r"infographic|comparison|compare|size-?guide|size-?chart|aplus|a\+|which-|pick-your|choose-your|feature-?(?:grid|table|chart)|(?<![a-z])vs-|-vs(?![a-z])", re.I)


def drop_infographics(urls: List[str]) -> List[str]:
    """Store marketing pictures (comparison charts, 'pick your model' banners, A+ content) are not shots of the product: dropped when real shots remain."""
    real = [u for u in urls if not _INFOGRAPHIC_HINTS.search(urllib.parse.unquote(u))]
    return real or urls


def clean_gallery(urls: List[str]) -> List[str]:
    """What the product page should show of a stored gallery: only addresses that can be a picture of the product, in the product's own shot order."""
    # s7.vitaminshoppe.com answers servers with 403: a stored gallery that still names it would lose its front shot and the card would fall through to the next picture
    # (the nutrition panel). The same pictures are on s7d2.scene7.com.
    urls = [re.sub(r"^https?://s7\.vitaminshoppe\.com/", "https://s7d2.scene7.com/", u, flags=re.I) if isinstance(u, str) else u for u in urls]
    kept = [u for u in urls if u and is_valid_product_image_url(u)]
    kept = drop_infographics(_one_product(_without_size_variants(kept)))
    out = coherent_gallery(kept) or urls[:1]
    return out


def _without_size_variants(urls: List[str]) -> List[str]:
    """The same picture requested at another size (`?odnWidth=1000`, `?w=600`) is one picture."""
    seen, out = set(), []
    for u in urls:
        key = u.split("?", 1)[0]
        if key not in seen:
            seen.add(key)
            out.append(u)
    return out


_SEO_SLUG = re.compile(r"/seo/([^/_]+?)_[0-9a-f-]{20,}", re.I)


def _one_product(urls: List[str]) -> List[str]:
    """Walmart-style `/seo/<product-name>_<id>` addresses name the product they show: a picture of another product (a bundle, a "customers also viewed" item) is dropped."""
    slugs = [m.group(1).lower() for m in (_SEO_SLUG.search(u) for u in urls) if m]
    if len(slugs) < 2:
        return urls
    own = slugs[0]
    return [u for u in urls if not (_SEO_SLUG.search(u) and _SEO_SLUG.search(u).group(1).lower() != own)]


def coherent_gallery(candidates: List[str]) -> List[str]:
    """
    A product page also carries sponsored items, "customers also viewed" pictures, promo banners and brand logos. When the page's pictures follow the common
    `<product-id>-<n>` naming, keep only the family that most of them belong to (the first candidate's family wins a tie), in shot order: the front photo `-01`
    leads, instead of whichever back or spec-sheet shot the page listed first. Pages without such naming are returned unchanged.
    """
    if len(candidates) < 3:
        return candidates
    fams = [_family(c) for c in candidates]
    counts: dict = {}
    for f in fams:
        if f:
            counts[(f[0], f[1])] = counts.get((f[0], f[1]), 0) + 1
    if not counts:
        return candidates
    first = next((f for f in fams if f), None)
    key = (first[0], first[1]) if first and counts[(first[0], first[1])] >= 2 else max(counts, key=lambda k: counts[k])
    if counts[key] < 2:
        return candidates
    by_number: dict = {}
    for c, f in zip(candidates, fams):
        if f and (f[0], f[1]) == key and f[2] not in by_number:
            by_number[f[2]] = c
    # Newegg numbers its shots differently from the common `-01` = front rule: -02 is the front box, -01 the specs card on the back (the Ryzen card showed that card)
    return [by_number[n] for n in sorted(by_number, key=lambda k: (_newegg_rank(by_number[k]), k))]


def _identity_tokens(page_url: str) -> List[str]:
    """Id-like tokens of the product page URL (digits of 5+, or a code with letters and digits) and its longest slug words."""
    path = urllib.parse.unquote(urllib.parse.urlparse(page_url or "").path or "").lower()
    ids, words = [], []
    for segment in re.split(r"[/_.]", path):
        for token in re.split(r"-", segment):
            if re.fullmatch(r"\d{5,}", token) or (re.search(r"\d", token) and re.search(r"[a-z]", token) and len(token) >= 6):
                ids.append(token)
            elif re.fullmatch(r"[a-z]{5,}", token):
                words.append(token)
    return ids + sorted(set(words), key=len, reverse=True)[:3]


def rank_image_candidates(candidates: List[str], page_url: str) -> List[str]:
    """
    Orders image candidates so the product's own photos come first: a URL that carries the page's product id (or slug words) beats a generic one,
    product-image paths beat site furniture (banners, teasers, carousels). Ties keep the original order, so nothing changes when nothing distinguishes them.
    """
    if len(candidates) < 2:
        return candidates
    tokens = _identity_tokens(page_url)
    ids = [t for t in tokens if re.search(r"\d", t)]
    words = [t for t in tokens if not re.search(r"\d", t)]

    def score(url: str) -> int:
        low = urllib.parse.unquote(url).lower()
        points = 0
        if any(t in low for t in ids):
            points += 4
        if any(w in low for w in words):
            points += 1
        if _PRODUCT_IMAGE_HINTS.search(low):
            points += 2
        if _WEAK_IMAGE_HINTS.search(low):
            points -= 3
        if _FRONT_IMAGE_HINTS.search(low):
            points += 3
        return points

    indexed = list(enumerate(candidates))
    indexed.sort(key=lambda pair: (-score(pair[1]), pair[0]))
    return [url for _, url in indexed]


def upgrade_cdn_image_url(url: str) -> str:
    """
    Transforms low-resolution CDN thumbnail URLs into full studio-resolution photographs.
    Specifically handles Amazon and major retailer CDN modifier patterns.
    """
    if not url:
        return ""

    clean_url = url.strip()
    # Vitamin Shoppe's own image host answers a server with 403 (a WAF); the same pictures are served, unblocked, by its Adobe Scene7 account.
    clean_url = re.sub(r"^https?://s7\.vitaminshoppe\.com/", "https://s7d2.scene7.com/", clean_url, flags=re.I)
    if clean_url.startswith("//"):
        clean_url = "https:" + clean_url
    clean_url = clean_url.replace("&amp;", "&")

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

    # Cloudinary transformations ('/image/upload/.../w_65/...'): a small width is a thumbnail; ask for 1200 px (same picture, larger). Hoka's grid thumbnail was 65 px wide.
    if "/image/upload/" in clean_url:
        def _bigger(m: "re.Match[str]") -> str:
            return f"w_1200" if int(m.group(1)) < 1200 else m.group(0)
        clean_url = re.sub(r"(?<=[/,])w_(\d+)(?=[,/])", _bigger, clean_url)
        clean_url = re.sub(r"(?<=[/,])h_(\d+)(?=[,/])", lambda m: "h_1200" if int(m.group(1)) < 1200 else m.group(0), clean_url)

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
        # (A picture's own address is never rewritten to a sibling's: -02 may not exist. expand_and_prioritize_images only orders the pictures the page showed.)




    # CDW minithumb upgrade to high-res master
    if "cdw.com" in clean_url:
        clean_url = re.sub(r"\?\$product_minithumb\$", "?$product_large$", clean_url)

    # Timberland / VF Corp CDN thumbnail upgrade to high-res master
    if "timberland.com" in clean_url or "assets.timberland.com" in clean_url:
        clean_url = re.sub(r"/images/(?:t_Thumbnail|t_ProductImage)/", "/images/t_img/w_1200/", clean_url)

    # B&H Photo thumbnail upgrade
    if "bhphotovideo.com" in clean_url:
        clean_url = re.sub(r"/(?:images/smallimages|images/thumbnails)/", "/images/images1000x1000/", clean_url)

    # Sephora thumbnail upgrade
    if "sephora.com" in clean_url:
        clean_url = re.sub(r"-(?:thumb|small)\.(jpg|png|webp)", r"-main.\1", clean_url, flags=re.I)

    # Croma media dimension upgrade
    if "croma.com" in clean_url:
        clean_url = re.sub(r"/resize\(\d+,\d+\)/", "/resize(1000,1000)/", clean_url)

    # Strip any accidental double-domain joining e.g. https://kurlon.com//kurlon.com/
    clean_url = re.sub(r"https?://([^/]+)//\1/", r"https://\1/", clean_url)

    # Logitech / Logitech G Cloudinary CDN dimension upgrade
    if "resource.logitech.com" in clean_url or "resource.logitechg.com" in clean_url:
        clean_url = re.sub(r"/w_\d+,h_\d+[^/]*/", "/w_1200,c_limit,q_auto,f_auto,dpr_1.0/", clean_url)

    # Shopify universal CDN high-res upgrade:
    # 1. Strip legacy _master. if present to avoid modern 404s
    # 2. Strip restrictive thumbnail dimensions (_small., _medium., _compact., _thumb., _100x100., etc.)
    # 3. Request high-res master dimensions via query param (?width=1600) rather than changing the base filename
    if "cdn.shopify.com" in clean_url or "/cdn/shop/" in clean_url:
        clean_url = clean_url.replace("_master.", ".")
        clean_url = re.sub(r"_(?:small|medium|compact|large|grande|thumb|100x100|200x200|300x300|600x600)\.", ".", clean_url)
        clean_url = re.sub(r"\?v=\d+&width=\d+", "?v=1&width=1600", clean_url)

    # WooCommerce / WordPress thumbnail stripping: '-300x300.jpg' -> '.jpg'
    # Guard: Sanity CMS and OpenCart cache asset IDs require the -<width>x<height> suffix
    if "sanity.io" not in clean_url and "media.sonos.com" not in clean_url and "image/cache" not in clean_url:
        if re.search(r"-\d{2,4}x\d{2,4}\.(jpe?g|png|webp)", clean_url, re.I):
            clean_url = re.sub(r"-\d{2,4}x\d{2,4}\.", ".", clean_url)

    return clean_url




async def validate_image_head(url: str) -> bool:
    """
    Asynchronously checks that an image URL exists (HTTP 200) and returns an image content-type,
    with strict multi-hop SSRF validation and redirect loop protection.
    """
    clean_url = upgrade_cdn_image_url(url.strip()) if url else ""
    if not clean_url or not await is_safe_url_host_async(clean_url) or not is_valid_product_image_url(clean_url):
        return False

    try:
        current_target = clean_url
        redirect_count = 0
        max_redirects = 3
        from app.scraper.browser_identity import CHROME_WIN_UA  # lazy: importing app.scraper pulls in this module
        fetch_headers = {
            "User-Agent": CHROME_WIN_UA
        }

        async with httpx.AsyncClient(timeout=4.0, follow_redirects=False) as client:
            while True:
                if not await is_safe_url_host_async(current_target) or not is_valid_product_image_url(current_target):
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
        logger.debug("image_resolver.validate_image_head: ignored error", exc_info=True)
    return False


MIN_IMAGE_BYTES = 1024
_MAX_PROBED = 6


async def _probe_image(url: str) -> Optional[bool]:
    """True: a real image answered. False: definitely unusable (404, not an image, tiny tracking pixel). None: inconclusive (network error, CDN refuses HEAD/bots)."""
    if not await is_safe_url_host_async(url):
        return False
    try:
        from app.scraper.browser_identity import CHROME_WIN_UA
        headers = {"User-Agent": CHROME_WIN_UA}
        target = url
        async with httpx.AsyncClient(timeout=4.0, follow_redirects=False) as client:
            for _hop in range(4):
                if not await is_safe_url_host_async(target) or not is_valid_product_image_url(target):
                    return False
                resp = await client.head(target, headers=headers)
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        return False
                    target = urllib.parse.urljoin(target, loc)
                    continue
                if resp.status_code == 200:
                    ctype = resp.headers.get("content-type", "").lower()
                    if "image" not in ctype or "svg" in ctype:
                        return False
                    length = resp.headers.get("content-length", "")
                    if length.isdigit() and int(length) < MIN_IMAGE_BYTES:
                        return False
                    return True
                if resp.status_code in (404, 410):
                    return False
                return None   # 403/405/429/5xx: the CDN may only dislike HEAD or a server; do not condemn the picture
    except Exception:
        logger.debug("image_resolver._probe_image: inconclusive", exc_info=True)
    return None


async def resolve_best_product_image(candidates: List[str]) -> Optional[str]:
    """
    Selects the best authentic product photograph: candidates are ordered (front shot first), then probed cheaply (HEAD: status, image content-type, minimum size)
    and the first that answers as a real image wins. A definitely dead candidate is skipped; when none could be confirmed (inconclusive probes, e.g. a CDN that
    refuses bots) the best-ranked string-valid one is returned rather than no photo.
    """
    import asyncio
    # prime the host-safety cache off the event loop, so the sync validators below are cache hits
    hosts: Dict[str, str] = {}
    for c in candidates or []:
        if c and isinstance(c, str):
            up = upgrade_cdn_image_url(c)
            h = (urlparse(up).hostname or "").lower()
            if h and h not in hosts:
                hosts[h] = up
    if hosts:
        await asyncio.gather(*(is_safe_url_host_async(u) for u in hosts.values()), return_exceptions=True)
    ordered = [u for u in expand_and_prioritize_images(candidates) if is_valid_product_image_url(u)]
    if not ordered:
        return None
    head = ordered[:_MAX_PROBED]
    verdicts = await asyncio.gather(*(_probe_image(u) for u in head), return_exceptions=True)
    inconclusive: Optional[str] = None
    for url, verdict in zip(head, verdicts):
        if verdict is True:
            return url
        if (verdict is None or isinstance(verdict, BaseException)) and inconclusive is None:
            inconclusive = url
    return inconclusive


def _newegg_rank(url: str) -> float:
    """Newegg numbers a product's photos -01 .. -04 (-02 is the front box shot, -03 perspective, -04 side, -01 the specs card). Unnumbered Newegg pictures sit between
    the shots and the specs card; non-Newegg pictures return 9 (no opinion)."""
    if not re.search(r"neweggimages\.com", url or "", re.I):
        return 9
    m = re.search(r"-(\d{2})\.(?:jpe?g|png|webp)", url, re.I)
    return {"02": 0, "03": 1, "04": 2, "01": 3}.get(m.group(1), 2.5) if m else 2.5


def front_shot_score(url: str) -> float:
    """Higher = more likely the front/hero product shot. Back-of-pack, nutrition, spec, barcode, swatch and label images score low."""
    low = urllib.parse.unquote(url or "").lower()
    points = 0.0
    if _FRONT_IMAGE_HINTS.search(low):
        points += 3
    if _WEAK_IMAGE_HINTS.search(low):
        points -= 3
    if _PRODUCT_IMAGE_HINTS.search(low):
        points += 1
    nr = _newegg_rank(low)
    if nr != 9:
        points += 2 - nr          # -02 best ... -01 worst
    else:
        fam = _family(url) if url else None
        if fam:
            points -= min(fam[2], 20) * 0.05   # earlier shots of a numbered family first
    return points


def reorder_front_first(urls: List[str]) -> List[str]:
    """The same pictures with the front product shot first (stable for ties). Pure function: safe to call from scripts on stored galleries."""
    cleaned = [u for u in urls if isinstance(u, str) and u]
    return [u for _, u in sorted(enumerate(cleaned), key=lambda p: (-front_shot_score(p[1]), p[0]))]


def reorder_stored_product_images(product) -> bool:
    """Reorders an already-stored product's gallery (front shot first) and refreshes `image_url`; no network, no rescrape. Returns True when something changed.
    The caller commits. From a script: `for p in products: reorder_stored_product_images(p)` then `await db.commit()` (or use reorder_all_stored_images)."""
    try:
        current = list(product.images_list or [])
    except Exception:
        current = []
    if not current:
        return False
    pool = list(current)
    main = getattr(product, "image_url", None)
    if main and image_identity_key(main) not in {image_identity_key(u) for u in pool}:
        pool.append(main)
    ordered = reorder_front_first(dedupe_images(pool))
    if not ordered:
        return False
    changed = ordered != current or main != ordered[0]
    if changed:
        product.images = json.dumps(ordered)
        product.image_url = ordered[0]
    return changed


async def reorder_all_stored_images(db, dry_run: bool = False) -> int:
    """Script helper: reorder every product's stored gallery (front shot first). Returns how many products changed; commits unless dry_run."""
    from sqlalchemy import select
    from app.models.product import Product
    changed = 0
    for product in (await db.execute(select(Product))).scalars():
        if reorder_stored_product_images(product):
            changed += 1
    if changed and not dry_run:
        await db.commit()
    return changed


def expand_and_prioritize_images(candidates: List[str]) -> List[str]:
    """
    Takes candidate image URLs, upgrades them to full resolution, deduplicates,
    and re-orders them so that the primary front / hero shot appears first
    (Newegg -02 front; back/nutrition/spec/barcode images last; otherwise the given order is kept for ties).
    """
    if not candidates:
        return []

    upgraded_candidates = dedupe_images([upgrade_cdn_image_url(c) for c in candidates if c and isinstance(c, str)])
    upgraded_candidates = [u for u in upgraded_candidates if is_valid_product_image_url(u)]

    if upgraded_candidates and "media-amazon.com/images/" in upgraded_candidates[0]:
        return upgraded_candidates      # Amazon's picture order is the store's own: its first picture is the main one
    if any(_newegg_rank(u) != 9 for u in upgraded_candidates):
        return sorted(upgraded_candidates, key=_newegg_rank)
    if any(_WEAK_IMAGE_HINTS.search(urllib.parse.unquote(u).lower()) or _FRONT_IMAGE_HINTS.search(urllib.parse.unquote(u).lower()) for u in upgraded_candidates):
        return reorder_front_first(upgraded_candidates)
    return upgraded_candidates


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _fallback_matches_product(haystack: str, title: str, brand: Optional[str] = None) -> bool:
    """A search-result picture is accepted only when its address / caption names the product: the brand (if known) and a model code, or most of the title's key words."""
    hay = _compact(haystack)
    if brand and _compact(brand) and _compact(brand) not in hay:
        return False
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", re.sub(r"\([^()]*\)|\[[^\[\]]*\]|[,|]", " ", title or ""))
    models = [_compact(w) for w in words if re.search(r"\d", w) and re.search(r"[A-Za-z]", w) and len(_compact(w)) >= 3]
    if models:
        return any(m in hay for m in models)
    sig = [_compact(w) for w in words if len(_compact(w)) >= 4][:5]
    if not sig:
        return False
    return sum(1 for w in sig if w in hay) >= max(2, (len(sig) + 1) // 2)


async def resolve_fallback_product_image(title: str, brand: Optional[str] = None) -> Optional[str]:
    """
    When scraping a product page yields no valid product image, queries Yahoo image search
    via curl_cffi with Chrome fingerprinting to retrieve an authentic high-resolution
    product photo from retailer CDNs or manufacturer websites matching the title and brand.
    """
    if not title:
        return None
    try:
        from curl_cffi.requests import AsyncSession
        from app.scraper.browser_identity import CHROME_TARGET
        
        clean_title = re.sub(r"\([^()]*\)|\[[^\[\]]*\]|[,|]", " ", title).strip()
        tokens = clean_title.split()[:7]
        query = " ".join(tokens)
        if brand and brand.lower() not in query.lower():
            query = f"{brand} {query}"

        url = f"https://images.search.yahoo.com/search/images?p={urllib.parse.quote(query)}"
        async with AsyncSession(impersonate=CHROME_TARGET) as s:
            resp = await s.get(url, timeout=6)
            if resp.status_code == 200 and resp.text:
                raw_matches = re.findall(r'imgurl=([^&"\']+)', resp.text)
                for raw in raw_matches:
                    img = urllib.parse.unquote(raw)
                    if is_valid_product_image_url(img):
                        pos = resp.text.find(raw)
                        context = urllib.parse.unquote(resp.text[pos:pos + 900]) if pos >= 0 else ""
                        if _fallback_matches_product(f"{img} {context}", title, brand):
                            return upgrade_cdn_image_url(img)
    except Exception as e:
        logger.debug(f"[Fallback Image Error] title '{title[:50]}': {e}")
    return None
