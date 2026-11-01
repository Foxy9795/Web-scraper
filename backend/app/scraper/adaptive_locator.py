"""
adaptive_locator.py — Self-Healing DOM Extraction Engine for PriceHound Gen 5.
Inspired by Scrapling / D4Vinci self-healing element locators.

Automatically locates genuine buy-box price, MRP, title, stock, and images
even when retailers randomize, hash, or rotate their CSS classes.
"""

import re
import logging
from typing import Optional, List, Tuple
from bs4 import BeautifulSoup, Tag
from app.scraper.base_parser import parse_numeric_price, ScrapedData
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer, is_promo_amount

_PROMO_AMOUNT_RE = re.compile(
    r"\b(?:cash\s*back|instant\s+(?:savings|discount)|bank\s+offer|eligible\s+(?:cards?|banks?)|no[\s-]cost\s+emi|emi\b|minimum\s+(?:transaction|order|purchase)|save\s+(?:up\s+to\s+)?[$₹€£]|"
    r"(?:extra|flat)\s+[$₹€£]?\s*\d[\d,]*\s+off|coupon|voucher|gift\s+card)",
    re.I,
)

logger = logging.getLogger("pricehound.adaptive_locator")

# Currency symbols and codes
CURRENCY_SYMBOLS = {"$": "USD", "₹": "INR", "€": "EUR", "£": "GBP", "¥": "JPY", "C$": "CAD", "A$": "AUD"}
NEGATIVE_CONTAINER_KEYWORDS = {"sponsored", "recommend", "similar", "related", "carousel", "frequently-bought", "banner", "footer"}
POSITIVE_BUYBOX_KEYWORDS = {"buybox", "product-pane", "product-main", "primary-details", "product-wrap", "product-summary", "pdp-overview"}


class AdaptiveElementLocator:
    """
    Self-healing DOM parser that dynamically scores HTML nodes based on semantic
    signals, currency proximity, font-weight hierarchy, and buy-box containers.
    """

    def extract_product_data(self, html: str, url: str, domain: str = "") -> Optional[ScrapedData]:
        if not html:
            return None

        soup = BeautifulSoup(html, "lxml")

        # Step 1: Strip noisy ad / tracking / recommendation trees
        for ad_node in soup.find_all(lambda tag: any(k in " ".join(tag.get("class", [])).lower() or k in tag.get("id", "").lower() for k in NEGATIVE_CONTAINER_KEYWORDS)):
            if ad_node.name not in ["html", "body", "main"]:
                ad_node.decompose()

        # Step 1B: Attempt Next.js / Nuxt / JSON-LD Hydration extraction
        hydration_data = self._extract_hydration_product(soup, url, domain)
        if hydration_data and hydration_data.price and hydration_data.price > 0:
            return hydration_data

        # Step 2: Extract primary Title
        title = self._extract_title(soup)
        if not title:
            return self._extract_semantic_markdown_fallback(soup, url, domain)

        # Step 3: Extract Buy-Box Price and Original Price (MRP)
        price, original_price, currency = self._extract_prices(soup, domain)
        if not price or price <= 0:
            return self._extract_semantic_markdown_fallback(soup, url, domain)



        # Step 4: Extract primary Image
        image_url = self._extract_image(soup)

        # Step 5: Extract Stock Status
        in_stock = self._extract_stock_status(soup)

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency=currency or "USD",
            image_url=image_url,
            in_stock=in_stock,
            url=url,
            store_domain=domain,
            resolution_layer="adaptive_self_healing_dom"
        )

    def _is_clean_title(self, t: str) -> bool:
        if not t or len(t.strip()) < 3:
            return False
        tl = t.lower()
        if "404 not found" in tl or "page not found" in tl or "access denied" in tl or "robot check" in tl:
            return False
        unprintable = sum(1 for c in t if c == '\ufffd' or (ord(c) < 32 and c not in '\t\n\r'))
        if unprintable > 2 or (len(t) > 0 and unprintable / len(t) > 0.08):
            return False
        return True

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        # Priority 1: h1 tags
        for h1 in soup.select("h1"):
            t = h1.get_text(strip=True)
            if len(t) >= 5 and "cart" not in t.lower() and "checkout" not in t.lower() and self._is_clean_title(t):
                return t

        # Priority 2: OpenGraph Title
        og_t = soup.select_one("meta[property='og:title'], meta[name='twitter:title']")
        if og_t and og_t.get("content"):
            cleaned = og_t.get("content").strip()
            if len(cleaned) >= 5 and self._is_clean_title(cleaned):
                return cleaned

        # Priority 3: Title tag
        if soup.title and soup.title.string:
            t = soup.title.string.strip()
            # Clean common retailer suffixes
            t = re.sub(r"\s*[-|–]\s*(Amazon|Walmart|Best Buy|Newegg|Flipkart|Target).*$", "", t, flags=re.IGNORECASE)
            if len(t) >= 5 and self._is_clean_title(t):
                return t

        return None

    def _extract_prices(self, soup: BeautifulSoup, domain: str) -> tuple:
        best_price = None
        orig_price = None
        detected_currency = "USD"

        # Check meta price tags first
        meta_price = soup.select_one("meta[property='product:price:amount'], meta[property='og:price:amount'], meta[itemprop='price']")
        if meta_price and meta_price.get("content"):
            parsed = parse_numeric_price(meta_price.get("content"))
            if parsed and parsed > 0:
                best_price = parsed

        meta_curr = soup.select_one("meta[property='product:price:currency'], meta[property='og:price:currency'], meta[itemprop='priceCurrency']")
        if meta_curr and meta_curr.get("content"):
            detected_currency = meta_curr.get("content").strip().upper()

        if best_price:
            return best_price, orig_price, detected_currency

        # Candidate element scoring
        candidates: List[Tuple[float, float, Tag]] = [] # (score, price_val, tag)

        price_pattern = re.compile(r"(\$|₹|€|£|¥|USD|INR|EUR|GBP)\s*([\d,]+\.?\d*)")

        for el in soup.find_all(["span", "div", "p", "strong", "b", "li"]):
            text = el.get_text(strip=True)
            m = price_pattern.search(text)
            if not m:
                continue

            if re.search(r'\b(results?|items?|products?|matches?|reviews?|ratings?|found|orders?|spent?)\b', text, re.IGNORECASE):
                continue
            if _PROMO_AMOUNT_RE.search(text) or is_promo_amount(text, m.start(), m.end()) or UniversalPriceSanitizer.is_disqualified_node(el):
                continue   # cashback / bank offer / EMI / "save ₹X" / "free shipping (up to $249 value)" amounts and carousel or financing nodes are never the selling price

            num = parse_numeric_price(m.group(0))
            if not num or num <= 0 or num > 500000:
                continue


            sym = m.group(1)
            detected_currency = CURRENCY_SYMBOLS.get(sym, sym)

            # Score this candidate
            score = 1.0
            classes = " ".join(el.get("class", [])).lower()
            ids = el.get("id", "").lower()
            parent_classes = " ".join(el.parent.get("class", [])).lower() if el.parent else ""

            # Positive indicators
            if any(k in classes or k in ids or k in parent_classes for k in ["price", "current", "hero", "amount", "sale", "now"]):
                score += 5.0
            if el.name in ["strong", "b", "h2", "h3"]:
                score += 2.0
            # Parent container is buy-box
            curr_parent = el.parent
            for _ in range(4):
                if not curr_parent or not hasattr(curr_parent, "get"):
                    break
                p_text = " ".join(curr_parent.get("class", [])).lower() + " " + curr_parent.get("id", "").lower()
                if any(k in p_text for k in POSITIVE_BUYBOX_KEYWORDS):
                    score += 4.0
                    break
                curr_parent = curr_parent.parent

            # Strike-through (Original / Was price)
            if any(k in classes or k in ids for k in ["was", "original", "strike", "list", "mrp", "regular"]):
                orig_price = num
                continue

            candidates.append((score, num, el))

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            best_price = candidates[0][1]

        return best_price, orig_price, detected_currency

    def _extract_image(self, soup: BeautifulSoup) -> Optional[str]:
        # Priority 1: OpenGraph image
        og_img = soup.select_one("meta[property='og:image'], meta[name='twitter:image']")
        if og_img and og_img.get("content"):
            return upgrade_cdn_image_url(og_img.get("content").strip())

        # Priority 2: Primary product image selectors
        img_el = soup.select_one("img.primary-image, img.product-image, img.main-image, img#landingImage, img.product-view-img-original")
        if img_el and img_el.get("src"):
            return upgrade_cdn_image_url(img_el.get("src").strip())

        return None

    def _extract_stock_status(self, soup: BeautifulSoup) -> bool:
        # Out-of-stock wording counts only when it is VISIBLE and nothing on the page can be added to a cart. A substring search of the whole page text read one shop's row
        # in a per-store stock table ("Edmonton West: Out of Stock", Memory Express) as the product being unavailable.
        from app.scraper.stock_signals import _GENERIC_OOS_PHRASES, page_says_unavailable
        return not page_says_unavailable(soup, _GENERIC_OOS_PHRASES)

    def _extract_hydration_product(self, soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:
        """
        Extracts product data from embedded Next.js (__NEXT_DATA__), Nuxt (__NUXT__),
        or JSON-LD script tags.
        """
        import json
        from app.scraper.jsonld_extractor import extract_schema_jsonld

        # 1. Check JSON-LD first
        jsonld = extract_schema_jsonld(str(soup), url)
        if jsonld and jsonld.price and jsonld.price > 0:
            jsonld.store_domain = domain
            jsonld.resolution_layer = "adaptive_jsonld_hydration"
            return jsonld

        # 2. Check Next.js __NEXT_DATA__
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                data = json.loads(next_script.string)
                props = data.get("props", {}).get("pageProps", {})
                prod = props.get("product") or props.get("initialData", {}).get("product") or props.get("item")
                if isinstance(prod, dict):
                    title = prod.get("title") or prod.get("name") or prod.get("productTitle")
                    p_val = prod.get("price") or prod.get("currentPrice") or prod.get("sellingPrice")
                    if p_val and title:
                        price = parse_numeric_price(str(p_val))
                        orig_price = parse_numeric_price(str(prod.get("regularPrice") or prod.get("wasPrice") or prod.get("listPrice") or ""))
                        currency = prod.get("currency") or prod.get("currencyCode") or "USD"
                        img = prod.get("imageUrl") or prod.get("image") or prod.get("primaryImage")
                        return ScrapedData(
                            title=str(title).strip(),
                            price=price,
                            original_price=orig_price,
                            currency=str(currency).upper(),
                            image_url=upgrade_cdn_image_url(str(img)) if img else None,
                            in_stock=bool(prod.get("inStock", True)),
                            url=url,
                            store_domain=domain,
                            resolution_layer="adaptive_nextjs_hydration"
                        )
            except Exception as e:
                logger.debug(f"Next.js hydration parse skipped: {e}")

        return None

    def _extract_semantic_markdown_fallback(self, soup: BeautifulSoup, url: str, domain: str = "") -> Optional[ScrapedData]:

        """
        Crawl4AI-inspired clean text and semantic window extraction fallback.
        Cleans the DOM to structured text and parses price-context windows.
        """
        # Make a copy of soup for text cleaning
        clean_soup = BeautifulSoup(str(soup), "lxml")
        for tag in clean_soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
            tag.decompose()

        text = clean_soup.get_text(separator="\n")
        lines = [line.strip() for line in text.splitlines() if len(line.strip()) > 1]
        
        # 1. Identify primary product title from top lines
        title_cand = None
        for line in lines[:15]:
            if len(line) > 12 and not any(p in line.lower() for p in ["menu", "cart", "account", "search", "sign in", "cookie", "privacy"]):
                title_cand = line
                break

        if not title_cand:
            return None

        # 2. Search for price tokens in proximity to title or with currency symbols
        prices_found = []
        for line in lines[:50]:
            # Ignore financing / monthly installments
            if any(term in line.lower() for term in ["/mo", "per month", "a month", "month", "klarna", "afterpay"]) or _PROMO_AMOUNT_RE.search(line):
                continue
            for match in re.finditer(r'([$₹£€])\s*([\d,]+(?:\.\d{1,2})?)', line):
                if is_promo_amount(line, match.start(), match.end()):
                    continue   # "FREE SHIPPING (UP TO $249 VALUE)", "orders over £39.99": a promotion's threshold, not the price
                sym, p_str = match.groups()
                val = parse_numeric_price(p_str)
                if val and 1.0 <= val <= 200000.0:
                    curr = CURRENCY_SYMBOLS.get(sym, "USD")
                    prices_found.append((val, curr))

        if not prices_found:
            return None

        # Sort candidate prices: buybox price is typically first prominent price
        final_price, final_curr = prices_found[0]
        orig_price = prices_found[1][0] if len(prices_found) > 1 and prices_found[1][0] > final_price else None

        img_url = self._extract_image(soup)

        return ScrapedData(
            title=title_cand,
            price=final_price,
            original_price=orig_price,
            currency=final_curr,
            image_url=img_url,
            in_stock=self._extract_stock_status(soup),
            url=url,
            store_domain=domain,
            resolution_layer="adaptive_semantic_text_fallback"
        )


adaptive_locator = AdaptiveElementLocator()


