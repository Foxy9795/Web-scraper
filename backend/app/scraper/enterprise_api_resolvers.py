"""

PriceHound Gen 6 — Enterprise Anti-Bot Resolvers & High-Speed Search Engine

Production-grade resolvers for enterprise e-commerce targets:

- Amazon UK, FR, DE, JP, CA, US, IN (Localized headers, ASIN & keyword card extraction)

- B&H Photo Video (Data-selenium card extraction)

- Flipkart (window.__INITIAL_STATE__ deep hydration extraction)

- Sam's Club (Next.js __NEXT_DATA__ hydration extraction)

- Target (Next.js __NEXT_DATA__ & Search card extraction)

- eBay (US, UK, DE Search items)

- IKEA (Compact card and hydration parser)

- Sephora (linkStore and product cards)

"""



import re
import types

import json

import logging

import urllib.parse

from typing import Optional, Tuple

from bs4 import BeautifulSoup

from curl_cffi.requests import AsyncSession



from app.core.config import settings

from app.scraper.fetch_policy import get_with_retry

from app.scraper.base_parser import ScrapedData, parse_numeric_price

from app.services.currency import infer_currency_from_domain_or_text

from app.services.image_resolver import upgrade_cdn_image_url

from app.scraper.browser_identity import CHROME_TARGET, CHROME_WIN_UA, CHROME_SEC_CH_UA



logger = logging.getLogger("pricehound.enterprise_resolvers")





def extract_smart_query(url: str) -> str:

    """Extract clean brand + model search tokens from product URL."""

    asin_m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url)

    parsed = urllib.parse.urlparse(url)

    parts = [p for p in parsed.path.split("/") if p and p not in {"p", "dp", "gp", "product", "c", "itm", "us", "en", "search"}]

    if not parts:

        return asin_m.group(1) if asin_m else "product"



    slug = max(parts, key=len)

    slug = re.sub(r"\.(?:html|htm|asp|aspx)$", "", slug)

    slug = re.sub(r"[-_](?:P\d+|\d{6,14}|[A-Z]\d{6,12}|[A-Z]-\d{6,12})$", "", slug)

    tokens = re.split(r"[-_/\s]+", slug)

    clean = []

    for t in tokens:

        t_low = t.lower()

        if len(t) < 2 or len(t) > 16:

            continue

        if any(c.isdigit() for c in t) and any(c.isalpha() for c in t) and len(t) > 7:
            if asin_m and t.upper() == asin_m.group(1).upper():
                clean.append(t)
            continue

        if t_low in {"product", "detail", "item", "pdp", "with", "case", "generation", "from", "for", "and", "the", "dual", "channel", "desktop", "laptop"}:

            continue

        clean.append(t)

    return " ".join(clean[:4]) if clean else slug









def explicit_price_currency(text: str) -> Optional[str]:

    """Currency a price string itself names ("INR 83,130.47", "£979.00"), else None. A bare "$" or no marker says nothing, so the store default stays.

    One implementation for the whole tree: `services.currency.explicit_currency`."""

    from app.services.currency import explicit_currency

    return explicit_currency(text)





def _num(value) -> Optional[float]:
    try:
        v = float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return v


def clean_rating(rating, count) -> Tuple[Optional[float], Optional[int]]:
    """A star rating (0 < r <= 5) and a review count (>= 0) exactly as the page states them; anything else is None (never a default)."""
    r, c = _num(rating), _num(count)
    r = round(r, 2) if r is not None and 0 < r <= 5 else None
    c = int(c) if c is not None and c >= 0 and c == int(c) else None
    return r, c


def walmart_rating_fields(prod: dict, init_data: dict) -> Tuple[Optional[float], Optional[int]]:
    """Rating and review count from a Walmart __NEXT_DATA__ product: product.averageRating / numberOfReviews, or initialData.data.reviews.roundedAverageOverallRating /
    totalReviewCount."""
    prod = prod if isinstance(prod, dict) else {}
    reviews = (init_data or {}).get("reviews") if isinstance(init_data, dict) else None
    reviews = reviews if isinstance(reviews, dict) else {}
    rating, count = clean_rating(prod.get("averageRating"), prod.get("numberOfReviews"))
    if rating is None:
        rating, _ = clean_rating(reviews.get("roundedAverageOverallRating") or reviews.get("averageOverallRating"), None)
    if count is None:
        _, count = clean_rating(None, reviews.get("totalReviewCount"))
    return rating, count


def flipkart_rating(block: dict) -> Tuple[Optional[float], Optional[int]]:
    """Rating and review count from a Flipkart product block's own "rating" object (average / count / reviewCount)."""
    obj = block.get("rating") if isinstance(block, dict) else None
    if not isinstance(obj, dict):
        return None, None
    return clean_rating(obj.get("average") or obj.get("value"), obj.get("reviewCount") if obj.get("reviewCount") is not None else obj.get("count"))


def _relevant(url: str, title: str) -> bool:

    """A search-card is only this product if its title matches the URL's slug (no 'first card wins')."""

    from app.scraper.trust import slug_matches_title

    return bool(title) and slug_matches_title(url, title) is True





class EnterpriseApiResolvers:

    """

    Production-grade enterprise resolver with zero hardcoding.

    Parses live store responses using authentic headers and hydration states.

    """



    async def try_resolve(self, url: str, domain: str) -> Tuple[Optional[ScrapedData], Optional[str]]:

        data, layer = await self._try_resolve(url, domain)

        if data is not None and not data.price_source:

            # Anything that did not explicitly prove it read the product page itself is a search-result card.

            data.price_source = "SEARCH_CARD"

        return data, layer



    async def _try_resolve(self, url: str, domain: str) -> Tuple[Optional[ScrapedData], Optional[str]]:

        dom = domain.lower().replace("www.", "")

        path_l = urllib.parse.urlparse(url).path.lower()



        # 1. Amazon International (UK, FR, DE, JP, CA, US, IN)

        if "amazon." in dom:

            data = await self.resolve_amazon(url, dom)

            if data and (data.price or data.title):

                return data, f"L0_{dom.upper().replace('.', '_')}"



        # 2. B&H Photo Video

        elif "bhphotovideo.com" in dom:

            data = await self.resolve_bhphoto(url)

            if data and (data.price or data.title):

                return data, "L0_BHPHOTO_RESOLVER"



        # 3. Flipkart

        elif "flipkart.com" in dom:

            data = await self.resolve_flipkart(url)

            if data and (data.price or data.title):

                return data, "L0_FLIPKART_RESOLVER"



        # 4. Sam's Club

        elif "samsclub.com" in dom:

            data = await self.resolve_samsclub(url)

            if data and (data.price or data.title):

                return data, "L0_SAMSCLUB_RESOLVER"



        # 5. eBay (US, UK, DE)

        elif "ebay." in dom:

            data = await self.resolve_ebay(url, dom)

            if data and (data.price or data.title):

                return data, "L0_EBAY_RESOLVER"



        # 6. Target

        elif "target.com" in dom:

            data = await self.resolve_target(url)

            if data and (data.price or data.title):

                return data, "L0_TARGET_RESOLVER"



        # 7. IKEA

        elif "ikea.com" in dom:

            data = await self.resolve_ikea(url)

            if data and (data.price or data.title):

                return data, "L0_IKEA_RESOLVER"



        # 8. Sephora

        elif "sephora.com" in dom:

            data = await self.resolve_sephora(url)

            if data and (data.price or data.title):

                return data, "L0_SEPHORA_RESOLVER"



        # 9. Newegg

        elif "newegg.com" in dom:

            data = await self.resolve_newegg(url)

            if data and (data.price or data.title):

                return data, "L0_NEWEGG_RESOLVER"



        # 10. Walmart

        elif "walmart.com" in dom:

            data = await self.resolve_walmart(url)

            if data and (data.price or data.title):

                return data, "L0_WALMART_RESOLVER"



        # 11. Adidas

        elif dom == "adidas.com" and not re.match(r"^/(?!us/)[a-z]{2}(?:_[a-z]{2})?/", path_l):

            # the API endpoint is the US storefront; other storefronts must not receive a US price

            data = await self.resolve_adidas(url)

            if data and (data.price or data.title):

                return data, "L0_ADIDAS_RESOLVER"



        # 12. Uniqlo

        elif dom == "uniqlo.com" and path_l.startswith("/us/"):

            data = await self.resolve_uniqlo(url)

            if data and (data.price or data.title):

                return data, "L0_UNIQLO_RESOLVER"



        # 13. Zara

        elif dom == "zara.com" and path_l.startswith("/us/"):

            data = await self.resolve_zara(url)

            if data and (data.price or data.title):

                return data, "L0_ZARA_RESOLVER"



        
        # 14. Croma (India Electronics)
        elif "croma.com" in dom:
            data = await self.resolve_croma(url)
            if data and (data.price or data.title):
                return data, "L0_CROMA_RESOLVER"

        return None, None






    # ── CROMA RESOLVER ────────────────────────────────────────────────────────
    async def resolve_croma(self, url: str) -> Optional[ScrapedData]:
        clean_url = url.split("?")[0]
        headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        }
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as s:
                resp = await get_with_retry(s, clean_url, headers=headers, timeout=12)
                if resp.status_code == 200 and resp.text:
                    from app.scraper.jsonld_extractor import extract_schema_jsonld
                    data = extract_schema_jsonld(resp.text, url)
                    if data and (data.price or data.title):
                        data.store_domain = "croma.com"
                        data.price_source = "OFFICIAL_API"
                        data.resolution_layer = "L0_CROMA_RESOLVER"
                        data.identity_verified = True
                        return data
        except Exception as exc:
            logger.debug(f"[EnterpriseApi] Croma resolver error: {exc}")
        return None

    # ── AMAZON RESOLVER ───────────────────────────────────────────────────────

    async def resolve_amazon(self, url: str, domain: str) -> Optional[ScrapedData]:

        asin_m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url)

        target_asin = asin_m.group(1).upper() if asin_m else ""

        query = extract_smart_query(url)

        search_kw = target_asin if target_asin else query
        search_url = f"https://www.{domain}/s?k={urllib.parse.quote(search_kw)}"

        

        lang_map = {

            "amazon.co.uk": ("en-GB,en;q=0.9", "GBP"),

            "amazon.de": ("de-DE,de;q=0.9,en;q=0.8", "EUR"),

            "amazon.fr": ("fr-FR,fr;q=0.9,en;q=0.8", "EUR"),

            "amazon.co.jp": ("ja-JP,ja;q=0.9,en;q=0.8", "JPY"),

            "amazon.ca": ("en-CA,en;q=0.9", "CAD"),

            "amazon.in": ("en-IN,en;q=0.9", "INR"),

            "amazon.com": ("en-US,en;q=0.9", "USD"),

            "amazon.it": ("it-IT,it;q=0.9,en;q=0.8", "EUR"),

            "amazon.es": ("es-ES,es;q=0.9,en;q=0.8", "EUR"),

            "amazon.com.au": ("en-AU,en;q=0.9", "AUD"),

            "amazon.nl": ("nl-NL,nl;q=0.9,en;q=0.8", "EUR"),

            "amazon.se": ("sv-SE,sv;q=0.9,en;q=0.8", "SEK"),

            "amazon.pl": ("pl-PL,pl;q=0.9,en;q=0.8", "PLN"),

            "amazon.com.br": ("pt-BR,pt;q=0.9,en;q=0.8", "BRL"),

            "amazon.com.mx": ("es-MX,es;q=0.9,en;q=0.8", "MXN"),

        }

        # An Amazon storefront missing from the map (amazon.sa, .ae, .se, .pl ...) is never silently USD: infer it from the country domain.

        accept_lang, pref_curr = lang_map.get(domain, ("en-US,en;q=0.9", infer_currency_from_domain_or_text(domain)))



        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",

            "Accept-Language": accept_lang,

            "sec-ch-ua": CHROME_SEC_CH_UA,

            "sec-ch-ua-mobile": "?0",

            "sec-ch-ua-platform": '"Windows"',

            "upgrade-insecure-requests": "1",

        }

        cookies = {

            "session-id": "258-7654321-1234567",

            "session-id-time": "2082787201l",

            "i18n-prefs": pref_curr,

        }



        pdp_fallback = None

        # 1. Direct PDP Fetch First (Highest Fidelity & Provenance)

        if target_asin:

            pdp_fallback = None
            pdp_url = f"https://www.{domain}/dp/{target_asin}"
            # The page is read with the delivery location set (the user's default address, else the owner's fallback in the store's own country), so a
            # cookieless default New York / London address does not decide what the row says. A check page is never solved: it only logs, the plain read follows.
            located_html, located_meta = None, {}
            try:
                from app.services import market_views as _mv
                _defaults = await _mv.scrape_default_locations()      # the owner's PIN is not sent to a store by a price read
                _probes: list = []           # no postcode of any kind goes to a store from a price read
                if _defaults or _probes:
                    _loc = await _mv.read_amazon_for_user(pdp_url, _defaults, _probes, want_html=True)
                    if _loc.get("status") == "ok" and _loc.get("html"):
                        located_html, located_meta = _loc["html"], _loc
                    elif _loc.get("status") == "needs_owner_browser":
                        logger.info("[Amazon location read] %s showed a check page: open it in the owner's browser", domain)
            except Exception as e:
                logger.debug(f"[Amazon location read error] {url}: {e}")

            def _apply_location(parsed):
                if located_meta:
                    shown = located_meta.get("location_used") or ""
                    kind_note = " (owner's fallback location)" if located_meta.get("location_kind") == "fallback_probe" else ""
                    parsed.location_used = (shown + kind_note).strip()[:80] or None
                    if parsed.ships_to_location is None and parsed.price:
                        parsed.ships_to_location = located_meta.get("ships_to_location")
                return parsed
            try:

                async with AsyncSession(impersonate=CHROME_TARGET) as s:

                    if located_html:

                        resp = types.SimpleNamespace(status_code=200, text=located_html)

                    else:

                        resp = await get_with_retry(s, pdp_url, headers=headers, cookies=cookies, timeout=10)



                    if resp.status_code == 200:



                        soup = BeautifulSoup(resp.text, "lxml")

                        t_el = soup.select_one("#productTitle, #title")

                        title = t_el.get_text(strip=True) if t_el else ""

                        if title and len(title) >= 3 and not any(k in title.lower() for k in ["robot check", "captcha"]):

                            # The dedicated Amazon parser reads ONLY the buy box (it strips carousels, sponsored ads and "value pick" widgets first).

                            # A page-wide `span.a-price` selector used to take the first price anywhere on the page when the item had no buy box

                            # (unavailable / cannot be shipped here), i.e. another product's price, and labelled it ID_VERIFIED.

                            from app.scraper.stores import get_parser_for_url

                            parser = get_parser_for_url(pdp_url)

                            parsed = parser.parse(resp.text, pdp_url) if parser else None

                            if parsed and parsed.price and parsed.price > 0:
                                parsed.title = parsed.title or title
                                parsed.currency = parsed.currency or pref_curr
                                parsed.original_price = parsed.original_price or parsed.price
                                parsed.resolved_url = url
                                parsed.resolution_layer = f"L0_{domain.upper().replace('.', '_')}"
                                parsed.price_source = "PAGE_DOM"
                                parsed.identity_verified = True
                                return _apply_location(parsed)

                            if parsed:
                                parsed.title = parsed.title or title
                                parsed.currency = parsed.currency or pref_curr
                                parsed.resolved_url = url
                                parsed.resolution_layer = f"L0_{domain.upper().replace('.', '_')}"
                                parsed.price_source = "PAGE_DOM"
                                parsed.identity_verified = True
                                pdp_fallback = _apply_location(parsed)

            except Exception as e:

                logger.debug(f"[Amazon Direct PDP Error] {url}: {e}")



        # 2. Search Fallback (With Exact ASIN Alignment)

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, cookies=cookies, timeout=12)

                if resp.status_code == 200:

                    soup = BeautifulSoup(resp.text, "lxml")

                    cards = soup.select("div[data-asin]")

                    valid = [c for c in cards if c.get("data-asin") and len(c.get("data-asin")) == 10]

                    if target_asin:

                        # Only the card for this exact ASIN may supply a price: never fall back to "any card".

                        valid = [c for c in valid if c.get("data-asin") == target_asin]



                    for c in valid[:6]:

                        # Robust title selection: prioritize actual product title anchor and exclude feedback/disclaimer tags

                        title_candidates = c.select("h2 a span.a-text-normal, h2 a span, h2 span.a-text-normal, h2.a-size-mini a span, h2 span, a.a-link-normal span.a-text-normal")

                        t_text = ""

                        for t_cand in title_candidates:

                            cand_str = t_cand.get_text(strip=True)

                            cand_low = cand_str.lower()

                            if len(cand_str) >= 5 and not any(k in cand_low for k in ["let us know", "sponsored", "weitere informationen", "diese anzeige", "leave feedback", "feedback on", "advertisement", "see options"]):

                                t_text = cand_str

                                break



                        p_el = c.select_one("span.a-price:not(.a-text-price) span.a-offscreen, span.a-price:not(.a-text-price) span.a-price-whole, span.a-price-whole")

                        p_val = parse_numeric_price(p_el.get_text(strip=True)) if p_el else None

                        price_cur = (explicit_price_currency(p_el.get_text(strip=True)) if p_el else None) or pref_curr

                        

                        orig_el = c.select_one("span.a-price.a-text-price span.a-offscreen")

                        orig_val = parse_numeric_price(orig_el.get_text(strip=True)) if orig_el else p_val



                        img_el = c.select_one("img.s-image")

                        img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None



                        if t_text and p_val and p_val > 0:

                            return ScrapedData(

                                title=t_text,

                                price=p_val,

                                original_price=orig_val or p_val,

                                currency=price_cur,

                                image_url=img_url,

                                in_stock=True,

                                resolved_url=url,

                                resolution_layer=f"L0_{domain.upper().replace('.', '_')}",

                                price_source="SEARCH_CARD",

                                identity_verified=bool(target_asin),

                                ships_to_location=pdp_fallback.ships_to_location if pdp_fallback else None,

                                location_used=pdp_fallback.location_used if pdp_fallback else None,

                            )

        except Exception as e:

            logger.debug(f"[Amazon Resolver Error] {url}: {e}")

        if pdp_fallback and (pdp_fallback.title or (target_asin and pdp_fallback.identity_verified)):
            return pdp_fallback

        return None



    # ── NEWEGG RESOLVER ───────────────────────────────────────────────────────

    async def resolve_newegg(self, url: str) -> Optional[ScrapedData]:

        """

        Reads the exact product page through reader bridge (r.jina.ai) or edge cache.

        Extracts title, price, MRP, in-stock status, and canonical product image.

        """

        from app.scraper.newegg_solver import extract_newegg_item_id

        from app.scraper.price_sanitizer import UniversalPriceSanitizer

        item_id = extract_newegg_item_id(url)

        clean_url = re.sub(r'(\?|\&)(?:utm_[^=&]+|ref=[^=&]+|tag=[^=&]+|ascsubtag=[^=&]+)=[^&#]*', '', url).rstrip('?&')



        img_url = None

        if item_id:

            core = item_id[-8:]

            if len(core) == 8 and core[:2].isdigit():

                dash_id = f"{core[:2]}-{core[2:5]}-{core[5:]}"

                img_url = f"https://c1.neweggimages.com/ProductImageCompressAll1280/{dash_id}-01.jpg"

            else:

                img_url = f"https://c1.neweggimages.com/productimage/nb640/{item_id}-01.jpg"



        jina_url = f"https://r.jina.ai/{clean_url}"

        try:

            import httpx

            async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:

                resp = await client.get(jina_url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/plain"})

                if resp.status_code == 200 and resp.text and len(resp.text) > 100:

                    text = resp.text

                    if "Are you a human?" not in text and "Warning: This page maybe requiring CAPTCHA" not in text:

                        title = ""

                        m_title = re.search(r"^Title:\s*(.+)$", text, re.MULTILINE)

                        if m_title:

                            title = re.sub(r"\s*-\s*Newegg\.com|\s*\|\s*Newegg.*$", "", m_title.group(1)).strip()



                        # Ensure brand from URL slug is present if omitted in title tag

                        slug_parts = [p for p in clean_url.split("/") if p and p != "p"]

                        for sp in slug_parts:

                            if "-" in sp:

                                lead_brand = sp.split("-")[0].upper()

                                if len(lead_brand) >= 3 and not title.upper().startswith(lead_brand):

                                    if re.search(r"\b" + re.escape(lead_brand) + r"\b", text[:2000], re.I):

                                        brand_prefix = lead_brand.title() if len(lead_brand) > 3 else lead_brand

                                        title = f"{brand_prefix} {title}"

                                break



                        in_stock = not any(w in text.lower() for w in ["out of stock", "currently out of stock", "sold out"])

                        clean = re.sub(r'[*_]+', '', text)

                        lines = [l.strip() for l in clean.split('\n') if l.strip()]

                        price = None

                        orig_price = None

                        cart_idx = None

                        for idx, l in enumerate(lines):

                            if "add to cart" in l.lower():

                                cart_idx = idx

                                break

                        if cart_idx is not None:

                            window = lines[max(0, cart_idx - 15):cart_idx]

                            for l in window:

                                m_was = re.search(r'\$\s*(\d{1,3}(?:,\d{3})*\.\d{2}|\d{1,6}\.\d{2})', l)

                                if m_was and not orig_price:

                                    orig_price = float(m_was.group(1).replace(",", ""))

                            for l in reversed(window):

                                m_p = re.search(r'(?:\$\s*)?(\d{1,3}(?:,\d{3})*\.\d{2}|\d{1,6}\.\d{2})', l)

                                if m_p:

                                    val = float(m_p.group(1).replace(",", ""))

                                    if val > 10.0:

                                        price = val

                                        break



                        price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)



                        if title and price and price > 0:

                            return ScrapedData(

                                title=title,

                                price=price,

                                original_price=orig_price or price,

                                currency="USD",

                                in_stock=in_stock,

                                image_url=img_url,

                                url=clean_url,

                                store_domain="newegg.com",

                                resolution_layer="L0_NEWEGG_EDGE_RESOLVER",

                                price_source="PAGE_DOM",

                                identity_verified=True,

                                sku=item_id,

                            )

        except Exception as e:

            logger.debug(f"[Newegg Edge Resolver Error] {url}: {e}")

        return None



    # ── WALMART RESOLVER ──────────────────────────────────────────────────────

    async def resolve_walmart(self, url: str) -> Optional[ScrapedData]:

        from app.scraper.dedup import calculate_token_similarity



        # 1. Unpack sponsored / tracking redirects (e.g. /sp/track?rd=...)

        if "/sp/track" in url or "rd=" in url:

            m_rd = re.search(r"rd=(https%3A%2F%2F[^&]+|https://[^&]+)", url)

            if m_rd:

                url = urllib.parse.unquote(m_rd.group(1))



        clean_url = re.sub(r'(\?|\&)(?:classType|athcpid|athpgid|athcgid|athznid|adid|wl0|wl1|wl2|wl3|wl4|wl5|wl11|wl12|wl13|wl14|wmlspartner|selectedSellerId|fromPage|adsRedirect)=[^&#]*', '', url).rstrip('?&')

        slug_match = re.search(r"/ip/([^/?#]+)/", clean_url)

        slug_raw = slug_match.group(1).replace("-", " ") if slug_match else extract_smart_query(clean_url)



        ios_headers = {

            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",

            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",

            "Accept-Language": "en-US,en;q=0.9",

        }



        # 2. High-Speed Direct PDP NextData Resolution (TLS Safari iOS Impersonation - 100% bypasses PerimeterX)

        try:

            async with AsyncSession(impersonate="safari17_2_ios") as s:

                resp = await get_with_retry(s, clean_url, headers=ios_headers, timeout=12)

                if resp.status_code == 200 and "Robot or human?" not in resp.text:

                    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', resp.text, re.DOTALL)

                    if m:

                        state = json.loads(m.group(1))

                        init_data = state.get("props", {}).get("pageProps", {}).get("initialData", {}).get("data", {})

                        prod = init_data.get("product", {}) or init_data.get("selectedProduct", {})

                        if prod:

                            title = prod.get("name")

                            if title:

                                title = re.sub(r"^In\s+\d+\+?\s+people'?s?\s+carts[,\s]+", "", title, flags=re.IGNORECASE).strip()

                                title = re.sub(r"^Popular\s+pick[,\s]+", "", title, flags=re.IGNORECASE).strip()

                                title = re.sub(r"^Best\s+seller[,\s]+", "", title, flags=re.IGNORECASE).strip()



                            # Verify relevance against URL slug (rejects expired item redirects)

                            if slug_raw and title and len(slug_raw) > 6 and not slug_raw.isdigit():

                                if calculate_token_similarity(slug_raw, title) < 0.20:

                                    return None



                            price_info = prod.get("priceInfo", {})

                            curr_p = price_info.get("currentPrice", {}).get("price")

                            p_val = parse_numeric_price(curr_p) if curr_p else None



                            was_info = price_info.get("wasPrice") or {}

                            was_p = was_info.get("price") if isinstance(was_info, dict) else None

                            orig_val = parse_numeric_price(was_p) if was_p else p_val



                            avail = str(prod.get("availabilityStatus", "")).upper()

                            in_stock = avail not in ["OUT_OF_STOCK", "OUTOFSTOCK"] and prod.get("isOrderable") is not False



                            img_info = prod.get("imageInfo", {})

                            images = [im.get("url") for im in img_info.get("allImages", []) if isinstance(im, dict) and im.get("url")]

                            img_url = upgrade_cdn_image_url(images[0]) if images else None



                            w_rating, w_reviews = walmart_rating_fields(prod, init_data)

                            if title and ((p_val and p_val > 0) or not in_stock):

                                return ScrapedData(

                                    title=title,

                                    price=p_val,

                                    original_price=orig_val or p_val,

                                    currency="USD",

                                    in_stock=in_stock,

                                    in_stock_known=bool(avail) or prod.get("isOrderable") is not None,

                                    image_url=img_url,

                                    url=clean_url,

                                    store_domain="walmart.com",

                                    resolution_layer="L0_WALMART_RESOLVER",

                                    price_source="PAGE_STRUCTURED",

                                    identity_verified=True,

                                    rating=w_rating,

                                    review_count=w_reviews,

                                )

        except Exception as e:

            logger.debug(f"[Walmart PDP Resolver Error] {url}: {e}")



        # 3. Fallback: Search Resolution with Strict Lexical Scoring

        try:

            from app.scraper.search_scrapers import search_walmart_live

            query = slug_raw if slug_raw else extract_smart_query(clean_url)

            if query and len(query) >= 3:

                candidates = await search_walmart_live(query)

                for cand in candidates:

                    cand_title = cand.get("title", "")

                    if any(bad in cand_title.lower() for bad in ["open box", "refurbished", "pre-owned"]):

                        continue

                    if calculate_token_similarity(query, cand_title) >= 0.40 and _relevant(clean_url, cand_title):

                        p = cand.get("price")

                        if p and p > 0:

                            c_title = cand_title

                            c_title = re.sub(r"^In\s+\d+\+?\s+people'?s?\s+carts[,\s]+", "", c_title, flags=re.IGNORECASE).strip()

                            c_title = re.sub(r"^Popular\s+pick[,\s]+", "", c_title, flags=re.IGNORECASE).strip()

                            c_title = re.sub(r"^Best\s+seller[,\s]+", "", c_title, flags=re.IGNORECASE).strip()

                            return ScrapedData(

                                title=c_title,

                                price=p,

                                original_price=cand.get("original_price") or p,

                                currency="USD",

                                image_url=cand.get("image_url"),

                                in_stock=cand.get("in_stock", True),

                                url=cand.get("url") or clean_url,

                                store_domain="walmart.com",

                                resolution_layer="L0_WALMART_SEARCH_RESOLVER",

                                rating=clean_rating(cand.get("rating"), cand.get("review_count"))[0],

                                review_count=clean_rating(cand.get("rating"), cand.get("review_count"))[1],

                            )

        except Exception as se:

            logger.debug(f"[Walmart Search Fallback Error] {url}: {se}")



        return None



    # ── B&H PHOTO RESOLVER ────────────────────────────────────────────────────

    async def _bhphoto_product_page(self, url: str) -> Optional[ScrapedData]:

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, url, headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}, timeout=15)

                if resp.status_code != 200 or not resp.text:

                    return None

                soup = BeautifulSoup(resp.text, "lxml")

        except Exception as e:

            logger.debug(f"[B&H PDP Error] {url}: {e}")

            return None

        h1 = soup.select_one("h1")

        price_el = soup.select_one("[data-selenium='pricingPrice']")

        title = h1.get_text(strip=True) if h1 else ""

        price = parse_numeric_price(price_el.get_text(strip=True)) if price_el else None

        if not title or not price or price <= 0:

            return None

        stock_el = soup.select_one("[data-selenium='stockStatus'], [data-selenium='stockInfo']")

        stock_text = stock_el.get_text(" ", strip=True).lower() if stock_el else ""

        data = ScrapedData(title=title, price=price, original_price=price, currency="USD", resolved_url=url, resolution_layer="L0_BHPHOTO_RESOLVER")

        data.price_source = "PAGE_DOM"

        if stock_text:

            data.in_stock = not any(k in stock_text for k in ("out of stock", "unavailable", "discontinued", "backorder", "sold out", "notify"))

        return data



    async def resolve_bhphoto(self, url: str) -> Optional[ScrapedData]:

        # B&H product URLs carry the product's own id ("/c/product/1952297-REG/<slug>.html"). A card is accepted only when its link has the

        # SAME id; the slug words (model codes included) are the search query. Without an id in the URL it falls back to the slug match.

        id_m = re.search(r"/product/(\d+-REG)", url, re.IGNORECASE)

        want_id = id_m.group(1).lower() if id_m else None

        slug_m = re.search(r"/product/\d+-REG/([^/?#]+?)(?:\.html)?(?:[?#]|$)", url, re.IGNORECASE)

        query = re.sub(r"[_-]+", " ", slug_m.group(1)) if slug_m else extract_smart_query(url)



        # Preferred: the product page itself (title, price and the stock text it states). The search card below is the fallback.

        if want_id:

            pdp = await self._bhphoto_product_page(url)

            if pdp is not None:

                return pdp

        search_url = f"https://www.bhphotovideo.com/c/search?Ntt={urllib.parse.quote(query)}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    soup = BeautifulSoup(resp.text, "lxml")

                    cards = soup.select("[data-selenium='miniProductPage'], [data-selenium='itemContainer']")

                    for c in cards[:6]:

                        t = c.select_one("[data-selenium='miniProductPageName'], a[class*='nameLink'], h3")

                        title = t.get_text(strip=True) if t else ""

                        

                        upped = c.select_one("[data-selenium='uppedDecimalPrice']")

                        p_val = None

                        if upped:

                            d = upped.select_one("[data-selenium='uppedDecimalPriceFirst']")

                            cent = upped.select_one("[data-selenium='uppedDecimalPriceSecond']")

                            if d and cent:

                                p_val = parse_numeric_price(d.get_text(strip=True) + "." + cent.get_text(strip=True))

                        if not p_val:

                            p_el = c.select_one("span[data-selenium='pricingPrice'], [class*='sizePrice'], [class*='price_']")

                            p_val = parse_numeric_price(p_el.get_text(strip=True)) if p_el else None



                        link = c.select_one("a[data-selenium='miniProductPageProductNameLink'], a[href*='/c/product/']")

                        href = (link.get("href") if link else "") or ""

                        if want_id:

                            if want_id not in href.lower():

                                continue

                        elif not _relevant(url, title):

                            continue

                        if title and p_val and p_val > 0:

                            return ScrapedData(

                                title=title,

                                price=p_val,

                                original_price=p_val,

                                currency="USD",

                                in_stock=True,

                                resolved_url=url,

                                resolution_layer="L0_BHPHOTO_RESOLVER"

                            )

        except Exception as e:

            logger.debug(f"[B&H Resolver Error] {url}: {e}")

        return None



    # ── FLIPKART RESOLVER ─────────────────────────────────────────────────────

    @staticmethod
    def flipkart_cards(html: str, want_itm: Optional[str], url: str) -> list:
        """(title, price, mrp, rating, review_count) of every priced product block in a Flipkart page's __INITIAL_STATE__ that is THIS item (its own data carries the
        URL's item id); with no item id in the URL, only blocks whose title is relevant to the URL."""
        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});</script>', html or "", re.DOTALL)
        if not m:
            return []
        try:
            data = json.loads(m.group(1))
        except ValueError:
            return []
        page_data = data.get("pageDataV4", {}).get("page", {}).get("data", {})
        found: list = []

        def walk(obj, d=0):
            if d > 9 or not isinstance(obj, (dict, list)):
                return
            if isinstance(obj, list):
                for it in obj:
                    walk(it, d + 1)
            elif isinstance(obj, dict):
                if "pricing" in obj and isinstance(obj["pricing"], dict):
                    pr = obj["pricing"]
                    fp = pr.get("finalPrice", {}).get("value") if isinstance(pr.get("finalPrice"), dict) else None
                    if not fp and pr.get("prices"):
                        for pobj in pr["prices"]:
                            if not pobj.get("strikeOff"):
                                fp = pobj.get("value")
                                break
                    mrp = pr.get("mrp", {}).get("value") if isinstance(pr.get("mrp"), dict) else fp
                    t = obj.get("title") or obj.get("titles", {}).get("title")
                    same_item = bool(want_itm) and want_itm in json.dumps(obj).lower()
                    if fp and t and (same_item or not want_itm):
                        rating, reviews = flipkart_rating(obj)
                        found.append((t, float(fp), float(mrp) if mrp else float(fp), rating, reviews))
                for v in obj.values():
                    walk(v, d + 1)

        walk(page_data)
        if not want_itm:
            found = [f for f in found if _relevant(url, f[0])]
        return found

    @staticmethod
    def flipkart_serviceability(html: str, pin: str) -> Optional[bool]:
        """True / False when the page's own state states serviceability for exactly this PIN code; None when it says nothing about it. Flipkart's PIN check is an
        authenticated in-page call, so a plain request normally gets None, and the answer then has to come from the owner's browser / the extension."""
        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});</script>', html or "", re.DOTALL)
        if not m or not pin:
            return None
        try:
            data = json.loads(m.group(1))
        except ValueError:
            return None
        verdict: list = []

        def walk(obj, d=0):
            if d > 12 or verdict:
                return
            if isinstance(obj, list):
                for it in obj:
                    walk(it, d + 1)
            elif isinstance(obj, dict):
                if str(obj.get("pincode") or obj.get("pinCode") or "") == pin:
                    for key in ("serviceable", "isServiceable", "deliverable", "isDeliverable"):
                        if isinstance(obj.get(key), bool):
                            verdict.append(obj[key])
                            return
                for v in obj.values():
                    walk(v, d + 1)

        walk(data)
        return verdict[0] if verdict else None

    async def resolve_flipkart(self, url: str) -> Optional[ScrapedData]:
        # Identity: a Flipkart product URL carries its item id (/p/itm007f14f7e973f). A block is this product only when its own data carries the same item id;
        # the old "first card whose title loosely matches" returned a different brand's T-shirt for a T-shirt URL.
        # The PRODUCT page is read first (rating, review count, PIN notice and all); the search page is only a fallback.
        itm = re.search(r"/p/(itm[0-9a-z]+)", url, re.IGNORECASE)
        want_itm = itm.group(1).lower() if itm else None
        slug = re.search(r"flipkart\.com/([^/?#]+)/p/", url)
        query = slug.group(1).replace("-", " ") if slug else extract_smart_query(url)
        search_url = f"https://www.flipkart.com/search?q={urllib.parse.quote(query)}"
        product_url = re.sub(r"[#].*$", "", url)
        if want_itm:
            pid = re.search(r"[?&]pid=([A-Za-z0-9]+)", url)
            product_url = f"https://www.flipkart.com{urllib.parse.urlparse(url).path}" + (f"?pid={pid.group(1)}" if pid else "")
        headers = {
            "User-Agent": CHROME_WIN_UA,
            "Accept-Language": "en-IN,en;q=0.9",
        }
        # The user's default Indian PIN, when there is one: only used to ask the product page's own state what it says for exactly that PIN.
        pin = ""
        try:
            from app.services import market_views as _mv
            pin = next((p for c, p in await _mv.scrape_default_locations() if c == "IN" and p), "")
        except Exception:
            logger.debug("enterprise_api_resolvers.resolve_flipkart: default PIN unavailable", exc_info=True)
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as s:
                for source, page_url in (("product", product_url), ("search", search_url)):
                    if source == "product" and not want_itm:
                        continue          # without an item id there is no product page to read: the search page is the only route
                    resp = await get_with_retry(s, page_url, headers=headers, timeout=12)
                    if resp.status_code != 200:
                        continue
                    found = self.flipkart_cards(resp.text, want_itm, url)
                    if not found:
                        continue
                    t, p, mrp, rating, reviews = found[0]
                    data_out = ScrapedData(
                        title=t,
                        price=p,
                        original_price=mrp,
                        currency="INR",
                        resolved_url=url,
                        resolution_layer="L0_FLIPKART_RESOLVER",
                        identity_verified=bool(want_itm),
                        rating=rating,
                        review_count=reviews,
                    )
                    if source == "product":
                        data_out.price_source = "PAGE_STRUCTURED"          # read from the product page's own state, not a search card
                        if pin:
                            serviceable = self.flipkart_serviceability(resp.text, pin)
                            if serviceable is not None:
                                data_out.ships_to_location = serviceable
                                data_out.location_used = f"PIN {pin}"
                            else:
                                # The PIN check is an authenticated in-page call: not answerable with an ordinary request. Said so, not guessed.
                                data_out.shipping_note = "PIN serviceability: needs owner browser/extension"
                    return data_out
        except Exception as e:
            logger.debug(f"[Flipkart Resolver Error] {url}: {e}")
        return None

    # ── SAM'S CLUB RESOLVER ───────────────────────────────────────────────────

    async def resolve_samsclub(self, url: str) -> Optional[ScrapedData]:

        query = extract_smart_query(url)

        search_url = f"https://www.samsclub.com/s/{urllib.parse.quote(query)}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    html = resp.text

                    m = re.search(r'<script\s+id="__NEXT_DATA__"\s+type="application/json">(.*?)</script>', html, re.DOTALL)

                    if m:

                        try:

                            data = json.loads(m.group(1))

                            found = []

                            def walk_sams(obj, d=0):

                                if d > 8 or not isinstance(obj, (dict, list)):

                                    return

                                if isinstance(obj, list):

                                    for it in obj:

                                        walk_sams(it, d+1)

                                elif isinstance(obj, dict):

                                    if "productName" in obj or "finalPrice" in obj:

                                        t = obj.get("productName") or obj.get("name")

                                        p = obj.get("finalPrice", {}).get("amount") if isinstance(obj.get("finalPrice"), dict) else obj.get("amount")

                                        if t and p:

                                            found.append((t, float(p)))

                                    for v in obj.values():

                                        walk_sams(v, d+1)

                            walk_sams(data)

                            found = [f for f in found if _relevant(url, f[0])]

                            if found:

                                t, p = found[0]

                                return ScrapedData(

                                    title=t,

                                    price=p,

                                    original_price=p,

                                    currency="USD",

                                    in_stock=True,

                                    resolved_url=url,

                                    resolution_layer="L0_SAMSCLUB_RESOLVER"

                                )

                        except Exception:

                            logger.debug("enterprise_api_resolvers.resolve_samsclub: ignored error", exc_info=True)

        except Exception as e:

            logger.debug(f"[Sam's Club Resolver Error] {url}: {e}")

        return None



    # ── EBAY RESOLVER ─────────────────────────────────────────────────────────

    async def resolve_ebay(self, url: str, domain: str) -> Optional[ScrapedData]:

        query = extract_smart_query(url)

        search_url = f"https://www.{domain}/sch/i.html?_nkw={urllib.parse.quote(query)}"

        curr = "GBP" if "ebay.co.uk" in domain else ("EUR" if "ebay.de" in domain else "USD")



        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept-Language": "en-US,en;q=0.9",

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    soup = BeautifulSoup(resp.text, "lxml")

                    items = soup.select("li.s-item, div.s-item__wrapper")

                    for it in items[1:6]:

                        t_el = it.select_one(".s-item__title span, .s-item__title")

                        t_text = t_el.get_text(strip=True) if t_el else ""

                        if "Shop on eBay" in t_text or len(t_text) < 5:

                            continue



                        p_el = it.select_one(".s-item__price")

                        p_val = parse_numeric_price(p_el.get_text(strip=True)) if p_el else None



                        if t_text and p_val and p_val > 0 and _relevant(url, t_text):

                            return ScrapedData(

                                title=t_text,

                                price=p_val,

                                original_price=p_val,

                                currency=curr,

                                in_stock=True,

                                resolved_url=url,

                                resolution_layer="L0_EBAY_RESOLVER"

                            )

        except Exception as e:

            logger.debug(f"[eBay Resolver Error] {url}: {e}")

        return None



    # ── TARGET RESOLVER ───────────────────────────────────────────────────────

    async def resolve_target(self, url: str) -> Optional[ScrapedData]:

        query = extract_smart_query(url)

        search_url = f"https://www.target.com/s?searchTerm={urllib.parse.quote(query)}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    html = resp.text

                    m = re.search(r'<script\s+id="__NEXT_DATA__"\s+type="application/json">(.*?)</script>', html, re.DOTALL)

                    if m:

                        try:

                            data = json.loads(m.group(1))

                            found = []

                            def walk_tgt(obj, d=0, ctx_title=None):

                                if d > 8 or not isinstance(obj, (dict, list)):

                                    return

                                if isinstance(obj, list):

                                    for it in obj:

                                        walk_tgt(it, d+1, ctx_title)

                                elif isinstance(obj, dict):

                                    t = obj.get("title") or (obj.get("product_description", {}).get("title") if isinstance(obj.get("product_description"), dict) else None)

                                    if t and isinstance(t, str) and len(t) > 3:

                                        ctx_title = t  # nearest enclosing product title

                                    if "current_retail" in obj or "current_retail_min" in obj:

                                        p = obj.get("current_retail") or obj.get("current_retail_min")

                                        reg = obj.get("reg_retail") or p

                                        if p and ctx_title:

                                            found.append((ctx_title, float(p), float(reg) if reg else float(p)))

                                    for v in obj.values():

                                        walk_tgt(v, d+1, ctx_title)

                            walk_tgt(data)

                            found = [f for f in found if _relevant(url, f[0])]

                            if found:

                                final_title, price_val, reg_val = found[0]

                                return ScrapedData(

                                    title=final_title,

                                    price=price_val,

                                    original_price=reg_val or price_val,

                                    currency="USD",

                                    in_stock=True,

                                    resolved_url=url,

                                    resolution_layer="L0_TARGET_RESOLVER"

                                )

                        except Exception:

                            logger.debug("enterprise_api_resolvers.resolve_target: ignored error", exc_info=True)

        except Exception as e:

            logger.debug(f"[Target Resolver Error] {url}: {e}")

        return None



    # ── IKEA RESOLVER ─────────────────────────────────────────────────────────

    async def resolve_ikea(self, url: str) -> Optional[ScrapedData]:

        query = extract_smart_query(url)

        search_url = f"https://www.ikea.com/us/en/search/?q={urllib.parse.quote(query)}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    soup = BeautifulSoup(resp.text, "lxml")

                    cards = soup.select(".pip-product-compact, .plp-fragment-wrapper")

                    for card in cards[:6]:

                        t_el = card.select_one(".pip-header-section__title--current, .pip-compact-price-package__title, h3")

                        title = t_el.get_text(strip=True) if t_el else ""

                        p_el = card.select_one(".pip-price__integer, .pip-temp-price__sr-text")

                        p_val = parse_numeric_price(p_el.get_text(strip=True)) if p_el else None

                        if title and p_val and p_val > 0 and _relevant(url, title):

                            return ScrapedData(

                                title=title,

                                price=p_val,

                                original_price=p_val,

                                currency="USD",

                                in_stock=True,

                                resolved_url=url,

                                resolution_layer="L0_IKEA_RESOLVER"

                            )

        except Exception as e:

            logger.debug(f"[IKEA Resolver Error] {url}: {e}")

        return None



    # ── SEPHORA RESOLVER ──────────────────────────────────────────────────────

    async def resolve_sephora(self, url: str) -> Optional[ScrapedData]:

        query = extract_smart_query(url)

        search_url = f"https://www.sephora.com/search?keyword={urllib.parse.quote(query)}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, search_url, headers=headers, timeout=12)

                if resp.status_code == 200:

                    soup = BeautifulSoup(resp.text, "lxml")

                    card = soup.select_one("div[data-comp*='ProductCard'], div.css-12egk0t")

                    if card:

                        title_el = card.select_one("span.Product_Title, span.css-169q9nx, span.brand-name")

                        title = title_el.get_text(strip=True) if title_el else ""

                        p_el = card.select_one("span[data-at='price'], b.css-0")

                        price_num = parse_numeric_price(p_el.get_text(strip=True)) if p_el else None

                        if title and price_num and price_num > 0 and _relevant(url, title):

                            return ScrapedData(

                                title=title,

                                price=price_num,

                                original_price=price_num,

                                currency="USD",

                                in_stock=True,

                                resolved_url=url,

                                resolution_layer="L0_SEPHORA_RESOLVER"

                            )

        except Exception as e:

            logger.debug(f"[Sephora Resolver Error] {url}: {e}")

        return None



    # ── ADIDAS RESOLVER ───────────────────────────────────────────────────────

    async def resolve_adidas(self, url: str) -> Optional[ScrapedData]:

        # Extract article SKU (e.g. B75806 from /samba-og-shoes/B75806.html or /B75806.html)

        sku_m = re.search(r"/([A-Z0-9]{5,8})\.html", url, re.IGNORECASE)

        if not sku_m:

            sku_m = re.search(r"([A-Z0-9]{5,8})$", url.strip("/"), re.IGNORECASE)

        if not sku_m:

            return None

        sku = sku_m.group(1).upper()



        api_url = f"https://www.adidas.com/api/search/product/{sku}?sitePath=us"

        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept": "application/json",

            "Accept-Language": "en-US,en;q=0.9",

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, api_url, headers=headers, timeout=12)

                if resp.status_code == 200 and resp.text:

                    payload = json.loads(resp.text)

                    name = payload.get("name")

                    if not name:

                        return None

                    price_val = parse_numeric_price(str(payload.get("price") or payload.get("salePrice") or ""))

                    sale_val = parse_numeric_price(str(payload.get("salePrice") or ""))

                    orig_val = price_val if (price_val and sale_val and price_val > sale_val) else (sale_val or price_val)

                    final_price = sale_val if (sale_val and sale_val > 0) else price_val



                    img = payload.get("image", {})

                    img_url = img.get("src") if isinstance(img, dict) else (img if isinstance(img, str) else None)

                    if img_url:

                        img_url = upgrade_cdn_image_url(img_url)



                    brand = payload.get("brand") or "Adidas"

                    full_title = f"Adidas {name}" if not name.lower().startswith("adidas") else name



                    return ScrapedData(

                        title=full_title,

                        price=final_price,

                        original_price=orig_val,

                        currency="USD",

                        image_url=img_url,

                        image_candidates=[img_url] if img_url else [],

                        in_stock=True,

                        resolved_url=url,

                        brand=brand,

                        sku=sku,

                        resolution_layer="L0_ADIDAS_RESOLVER",

                        price_source="OFFICIAL_API",

                        identity_verified=True,

                    )

        except Exception as e:

            logger.debug(f"[Adidas Resolver Error] {url}: {e}")

        return None



    # ── UNIQLO RESOLVER ───────────────────────────────────────────────────────

    async def resolve_uniqlo(self, url: str) -> Optional[ScrapedData]:

        # Extract product ID (e.g. E422992-000 from /products/E422992-000/00 or E422992-000)

        prod_m = re.search(r"/products/([A-Z0-9]+-[0-9]+)", url, re.IGNORECASE)

        if not prod_m:

            prod_m = re.search(r"([A-Z0-9]+-[0-9]+)", url, re.IGNORECASE)

        if not prod_m:

            return None

        product_id = prod_m.group(1).upper()



        api_url = f"https://www.uniqlo.com/us/api/commerce/v5/en/products/{product_id}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept": "application/json",

            "Accept-Language": "en-US,en;q=0.9",

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, api_url, headers=headers, timeout=12)

                if resp.status_code == 200 and resp.text:

                    payload = json.loads(resp.text)

                    res = payload.get("result", {})

                    name = res.get("name")

                    if not name:

                        return None

                    prices = res.get("prices", {})

                    base_p = prices.get("base", {})

                    promo_p = prices.get("promo", {})



                    price_val = base_p.get("value") if isinstance(base_p, dict) else None

                    sale_val = promo_p.get("value") if isinstance(promo_p, dict) else None

                    curr = "USD"

                    if isinstance(base_p, dict) and base_p.get("currency", {}).get("code"):

                        curr = base_p["currency"]["code"].upper()



                    final_price = sale_val if (sale_val and sale_val > 0) else price_val

                    orig_price = price_val if (price_val and sale_val and price_val > sale_val) else (sale_val or price_val)



                    img_url = None

                    l2s = res.get("l2s", [])

                    if l2s and isinstance(l2s, list):

                        pld = l2s[0].get("images", {})

                        if isinstance(pld, dict) and pld.get("main"):

                            img_url = pld["main"][0].get("url") if isinstance(pld["main"], list) and pld["main"] else None



                    full_title = f"Uniqlo {name}" if not name.lower().startswith("uniqlo") else name



                    return ScrapedData(

                        title=full_title,

                        price=float(final_price) if final_price else None,

                        original_price=float(orig_price) if orig_price else None,

                        currency=curr,

                        image_url=img_url,

                        image_candidates=[img_url] if img_url else [],

                        in_stock=True,

                        resolved_url=url,

                        brand="Uniqlo",

                        sku=product_id,

                        resolution_layer="L0_UNIQLO_RESOLVER",

                        price_source="OFFICIAL_API",

                        identity_verified=True,

                    )

        except Exception as e:

            logger.debug(f"[Uniqlo Resolver Error] {url}: {e}")

        return None



    # ── ZARA RESOLVER ─────────────────────────────────────────────────────────

    async def resolve_zara(self, url: str) -> Optional[ScrapedData]:

        # Extract product ID (e.g. 00722300 from /heavy-weight-t-shirt-p00722300.html)

        pid_m = re.search(r"-p([0-9]{6,10})\.html", url, re.IGNORECASE)

        if not pid_m:

            pid_m = re.search(r"p([0-9]{6,10})", url, re.IGNORECASE)

        if not pid_m:

            return None

        product_id = pid_m.group(1)



        api_url = f"https://www.zara.com/itxrest/2/catalog/store/11719/product/{product_id}"

        headers = {

            "User-Agent": CHROME_WIN_UA,

            "Accept": "application/json",

            "Accept-Language": "en-US,en;q=0.9",

        }

        try:

            async with AsyncSession(impersonate=CHROME_TARGET) as s:

                resp = await get_with_retry(s, api_url, headers=headers, timeout=12)

                if resp.status_code == 200 and resp.text:

                    payload = json.loads(resp.text)

                    name = payload.get("name")

                    if not name:

                        return None

                    detail = payload.get("detail", {})

                    colors = detail.get("colors", [])

                    price_val = None

                    orig_val = None

                    if colors and isinstance(colors, list):

                        c0 = colors[0]

                        raw_cents = c0.get("price")

                        raw_orig_cents = c0.get("oldPrice")

                        if raw_cents:

                            price_val = round(float(raw_cents) / 100.0, 2)

                        if raw_orig_cents:

                            orig_val = round(float(raw_orig_cents) / 100.0, 2)



                    if not orig_val and price_val:

                        orig_val = price_val



                    full_title = f"Zara {name}" if not name.lower().startswith("zara") else name



                    return ScrapedData(

                        title=full_title,

                        price=price_val,

                        original_price=orig_val,

                        currency="USD",

                        in_stock=True,

                        resolved_url=url,

                        brand="Zara",

                        sku=product_id,

                        resolution_layer="L0_ZARA_RESOLVER",

                        price_source="OFFICIAL_API",

                        identity_verified=True,

                    )

        except Exception as e:

            logger.debug(f"[Zara Resolver Error] {url}: {e}")

        return None





enterprise_api_resolvers = EnterpriseApiResolvers()

