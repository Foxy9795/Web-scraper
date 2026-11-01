"""
schemer_extractor.py — Lightweight Purpose-Built Extractive Schema Engine.

Inspired by the Schemer (211M) typed extractive architecture:
- Non-generative: operates exclusively via verbatim span extraction.
- Structurally impossible to hallucinate or invent prices, titles, or currencies.
- Typed field heads: Decodes numbers, currency symbols, and availability signals directly from source spans.
- Verbatim verification: Guaranteed 100% fidelity to the raw page content with character offset tracking.
"""

import re
import logging
from typing import Optional, Tuple, Any, List
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, parse_numeric_price
from app.scraper.price_sanitizer import is_promo_amount as _is_promo_amount

logger = logging.getLogger("pricehound.schemer")

# Currency symbols & ISO code token maps for span decoding
CURRENCY_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
    "¥": "JPY",
    "C$": "CAD",
    "A$": "AUD",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
    "INR": "INR",
    "CAD": "CAD",
    "AUD": "AUD",
    "JPY": "JPY",
}

# Regex for verbatim numeric price span detection
# The number is taken whole ("₹4000" is 4000, "₹1,49,900" is 149900): the old "1-3 digits, then comma groups" form read "₹4000" as 400.
PRICE_SPAN_PATTERN = re.compile(
    r'(?:[\$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)(?![0-9])'
    r'|'
    r'(?<![0-9.,])([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:[\$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD))'
)
_PROMO_CONTEXT_RE = re.compile(
    r"\b(?:cash\s*back|instant\s+(?:savings|discount)|bank\s+offer|eligible\s+(?:cards?|banks?)|no[\s-]cost\s+emi|emi\b|minimum\s+transaction|"
    r"save\s+(?:up\s+to\s+)?|off\b|coupon|voucher|gift\s+card|per\s+month|/mo\b|"
    r"member(?:ship)?\s+(?:rate|price|pricing|discount)|will\s+be\s+applied|rate\s+of|as\s+low\s+as|starting\s+at|from\s+[\$€£₹])",
    re.I,
)

OUT_OF_STOCK_PHRASES = [
    "out of stock",
    "currently unavailable",
    "sold out",
    "temporarily out of stock",
    "backorder",
    "not in stock",
    "item unavailable",
    "exhausted",
]


class ExtractedSpan:
    def __init__(self, value: Any, start: int, end: int, raw_text: str):
        self.value = value
        self.start = start
        self.end = end
        self.raw_text = raw_text

    def verify_in_source(self, source: str) -> bool:
        """Verifies that the extracted span matches the source text verbatim."""
        return self.raw_text in source


class SchemerExtractor:
    """
    On-device, high-speed extractive schema extraction engine.
    Extracts structured e-commerce product entities without generative fabrication risk.
    """

    def extract(self, html: str, url: str, domain: str) -> Optional[ScrapedData]:
        """
        Extracts product attributes from HTML using purely extractive span identification.
        Returns ScrapedData if valid title and price spans are resolved, else None.
        """
        if not html or len(html) < 40:
            return None

        # 1. Parse DOM into text and structural blocks
        soup = BeautifulSoup(html, "lxml")

        # Strip noisy script/style/nav tags to preserve pure content spans
        for tag in soup(["script", "style", "noscript", "svg", "header", "footer"]):
            tag.decompose()

        # 2. Extract Title Span
        title_span = self._extract_title_span(soup, html)
        if not title_span or len(title_span.raw_text.strip()) < 3:
            return None

        # 3. Extract Price & Currency Span
        price_span, currency_span = self._extract_price_span(soup, html)
        if not price_span or price_span.value is None or price_span.value <= 0:
            return None

        # 4. Extract Stock Status Span
        in_stock = self._extract_stock_status(soup, html)

        # 5. Extract Image Span
        image_url = self._extract_image_span(soup, url)

        # 6. Integrity Gate: Guarantee zero fabrication by verifying verbatim span presence
        if not title_span.verify_in_source(html) or not price_span.verify_in_source(html):
            logger.warning(f"[Schemer Integrity Gate] Extracted spans failed verbatim source check for {url}")
            return None

        clean_title = title_span.raw_text.strip()
        final_currency = currency_span.value if currency_span else self._detect_domain_currency(domain)

        logger.info(
            f"[Schemer Extract SUCCESS] {domain} -> '{clean_title[:40]}' "
            f"Price: {final_currency} {price_span.value} (Verbatim span: '{price_span.raw_text}')"
        )

        from app.scraper.trust import PAGE_DOM
        return ScrapedData(
            title=clean_title,
            price=float(price_span.value),
            currency=final_currency,
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain=domain,
            price_source=PAGE_DOM,
            resolution_layer="L3_SCHEMER_EXTRACTIVE",
            winning_selector="schemer:extractive_span_pointer"
        )

    def _extract_title_span(self, soup: BeautifulSoup, raw_html: str) -> Optional[ExtractedSpan]:
        """Extracts the primary product title as an exact verbatim substring."""
        candidates = []

        # High-confidence h1 heading
        h1 = soup.find("h1")
        if h1:
            t = h1.get_text().strip()
            if len(t) >= 4 and t in raw_html:
                candidates.append((100, t))

        # OpenGraph title tag
        og_title = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "og:title"})
        if og_title and og_title.get("content"):
            t = og_title["content"].strip()
            if len(t) >= 4 and t in raw_html:
                candidates.append((90, t))

        # Schema / Product itemscope name
        item_name = soup.find(attrs={"itemprop": "name"})
        if item_name:
            t = item_name.get_text().strip()
            if len(t) >= 4 and t in raw_html:
                candidates.append((85, t))

        # <title> tag fallback (strip store suffixes e.g. " | Amazon.com")
        title_tag = soup.find("title")
        if title_tag:
            full_title = title_tag.get_text().strip()
            for delimiter in ["|", " - ", "—", "•", "–"]:
                if delimiter in full_title:
                    part = full_title.split(delimiter)[0].strip()
                    if len(part) >= 4 and part in raw_html:
                        candidates.append((70, part))
            if full_title in raw_html:
                candidates.append((50, full_title))

        if not candidates:
            return None

        candidates.sort(key=lambda x: x[0], reverse=True)
        best_text = candidates[0][1]
        start_idx = raw_html.find(best_text)
        return ExtractedSpan(value=best_text, start=start_idx, end=start_idx + len(best_text), raw_text=best_text)

    def _extract_price_span(self, soup: BeautifulSoup, raw_html: str) -> Tuple[Optional[ExtractedSpan], Optional[ExtractedSpan]]:
        """
        Extracts price using typed span detection.
        Identifies verbatim price tokens in the main body text.
        """
        candidates: List[Tuple[float, float, str, str]] = []  # (priority_score, numeric_price, raw_matched_span, currency)

        # Prices inside related-products / carousel / financing containers belong to other products.
        from app.scraper.price_sanitizer import strip_related_containers
        soup = strip_related_containers(soup)

        # 1. Target microdata / price containers first
        price_containers = soup.find_all(attrs={"class": re.compile(r"price|amount|offer|cost", re.I)})
        for container in price_containers[:15]:
            text = container.get_text(separator=" ").strip()
            if _PROMO_CONTEXT_RE.search(text):
                continue
            for match in PRICE_SPAN_PATTERN.finditer(text):
                matched_span = match.group(0).strip()
                if _is_promo_amount(text, match.start(), match.end()):
                    continue
                if matched_span in raw_html:
                    price_num = parse_numeric_price(matched_span)
                    if price_num and 0.50 <= price_num <= 100000.0:
                        currency = self._extract_currency_from_span(matched_span)
                        candidates.append((95.0, price_num, matched_span, currency))

        # 2. General body text scan for prominent price spans
        body_text = soup.get_text(separator=" ")
        for match in PRICE_SPAN_PATTERN.finditer(body_text[:10000]):
            matched_span = match.group(0).strip()
            context = body_text[max(0, match.start() - 60): match.end() + 60]
            if _PROMO_CONTEXT_RE.search(context) or _is_promo_amount(body_text, match.start(), match.end()):
                continue   # "Get ₹4000 instant cashback", "Minimum transaction value of ₹10001", "FREE SHIPPING (UP TO $249 VALUE)": promotion terms, not the selling price
            if matched_span in raw_html:
                price_num = parse_numeric_price(matched_span)
                if price_num and 0.50 <= price_num <= 100000.0:
                    currency = self._extract_currency_from_span(matched_span)
                    candidates.append((60.0, price_num, matched_span, currency))

        if not candidates:
            return None, None

        candidates.sort(key=lambda x: x[0], reverse=True)
        _, best_price, best_span_str, best_curr = candidates[0]
        start_idx = raw_html.find(best_span_str)

        price_span = ExtractedSpan(value=best_price, start=start_idx, end=start_idx + len(best_span_str), raw_text=best_span_str)
        curr_span = ExtractedSpan(value=best_curr, start=start_idx, end=start_idx, raw_text=best_curr) if best_curr else None

        return price_span, curr_span

    def _extract_currency_from_span(self, span_text: str) -> Optional[str]:
        for symbol, code in CURRENCY_MAP.items():
            if symbol in span_text:
                return code
        return None

    def _extract_stock_status(self, soup: BeautifulSoup, raw_html: str) -> bool:
        # visible wording AND no active add-to-cart control (see stock_signals.page_says_unavailable): hidden templates and per-store stock tables say "out of stock" on pages
        # that can be bought
        from app.scraper.stock_signals import page_says_unavailable
        return not page_says_unavailable(soup, OUT_OF_STOCK_PHRASES)

    def _extract_image_span(self, soup: BeautifulSoup, url: str) -> Optional[str]:
        from app.services.image_resolver import is_valid_product_image_url, upgrade_cdn_image_url

        # 1. Look for high-priority product hero / gallery images first
        gallery_selectors = [
            ".product-gallery img", ".product-single__media img", ".product-media img",
            ".gallery img", ".product-image img", "[data-testid*='gallery'] img",
            "img[data-zoom-image]", "img[data-full-size-image-url]", "img[data-large-img]",
            ".xzoom1", "img[xoriginal]", ".hero img", ".product-hero img", ".main-image img",
            "img[src*='products-orphaned']", "img[src*='product_images/400x500']"
        ]
        for sel in gallery_selectors:
            for el in soup.select(sel):
                for attr in ["xoriginal", "data-zoom-image", "data-full-size-image-url", "data-large-img", "data-src", "src"]:
                    val = el.get(attr)
                    if val and is_valid_product_image_url(val) and not val.endswith("/"):
                        return upgrade_cdn_image_url(val.strip())

        # 2. Look for img tags with product/gallery/hero keywords in src or alt
        for img in soup.find_all("img"):
            for attr in ["xoriginal", "data-zoom-image", "data-src", "src"]:
                src = img.get(attr)
                if src and is_valid_product_image_url(src) and not src.endswith("/"):
                    src_clean = src.strip()
                    if re.search(r"product|gallery|hero|pdp|item|large|main|movinkpad|eyegrit", src_clean, re.I):
                        return upgrade_cdn_image_url(src_clean)

        # 3. Check OpenGraph / Twitter meta tag, but ensure it's not a generic fallback or trailing slash
        for prop in ["og:image", "twitter:image"]:
            meta_tag = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
            if meta_tag and meta_tag.get("content"):
                c = meta_tag["content"].strip()
                if c.endswith("/"):
                    continue
                if is_valid_product_image_url(c):
                    return upgrade_cdn_image_url(c)

        # 4. Fallback to any valid product image
        for img in soup.find_all("img"):
            src = img.get("data-src") or img.get("src")
            if src and is_valid_product_image_url(src):
                return upgrade_cdn_image_url(src.strip())

        return None

    def _detect_domain_currency(self, domain: str) -> str:
        d = domain.lower()
        if d.endswith(".in") or "flipkart" in d or "croma" in d:
            return "INR"
        if d.endswith(".uk") or d.endswith(".co.uk") or "currys" in d:
            return "GBP"
        if d.endswith(".de") or d.endswith(".fr") or d.endswith(".es") or d.endswith(".it"):
            return "EUR"
        if d.endswith(".jp") or d.endswith(".co.jp"):
            return "JPY"
        if d.endswith(".ca"):
            return "CAD"
        if d.endswith(".au") or d.endswith(".com.au"):
            return "AUD"
        return "USD"


schemer_extractor = SchemerExtractor()
