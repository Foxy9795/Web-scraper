r"""
custom_rule_extractor.py — Universal Visual & Custom CSS/XPath Rule Extractor Engine.
Inspired by changedetection.io & PriceBuddy.

Enables tracking arbitrary websites by user-defined:
  - CSS Selectors (e.g. "span.price-value", "#pdp-title")
  - XPath Expressions (e.g. "//div[@class='current-price']/text()")
  - Regex Extraction Patterns (e.g. r"\$([0-9,]+\.[0-9]{2})")
"""

import asyncio
import re
import logging
from typing import Dict, Any, Optional
from bs4 import BeautifulSoup
from lxml import html as lxml_html
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.cascade import ScraperCascade

logger = logging.getLogger("pricehound.custom_extractor")


MAX_REGEX_LENGTH = 200
MAX_REGEX_SUBJECT_CHARS = 400_000
# Nested/overlapping quantifiers such as (a+)+ , (.*)* , (\d+)*  are the classic catastrophic-backtracking shapes.
_NESTED_QUANTIFIER_RE = re.compile(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)\s*[+*{]")


def _safe_regex_search(pattern: str, text: str) -> Optional["re.Match[str]"]:
    """
    Runs a user-supplied regex with guard rails (ReDoS defence): bounded pattern length, a rejection of
    nested-quantifier shapes, and a bounded subject size. Invalid or unsafe patterns simply don't match.
    """
    if not pattern or len(pattern) > MAX_REGEX_LENGTH or _NESTED_QUANTIFIER_RE.search(pattern):
        logger.warning("Rejected unsafe or oversized custom price_regex")
        return None
    try:
        return re.search(pattern, text[:MAX_REGEX_SUBJECT_CHARS])
    except re.error as exc:
        logger.debug(f"Invalid custom price_regex: {exc}")
        return None


def extract_field_by_rule(soup: BeautifulSoup, tree: Any, rule: str) -> Optional[str]:
    """
    Extracts text using either an XPath expression (starts with // or /) or CSS selector.
    """
    if not rule or not rule.strip():
        return None

    rule = rule.strip()

    # 1. XPath evaluation
    if rule.startswith("//") or rule.startswith("/"):
        try:
            if tree is not None:
                matches = tree.xpath(rule)
                if matches:
                    first = matches[0]
                    if hasattr(first, "text"):
                        return str(first.text).strip()
                    elif isinstance(first, str):
                        return first.strip()
                    elif hasattr(first, "text_content"):
                        return str(first.text_content()).strip()
        except Exception as e:
            logger.debug(f"XPath rule evaluation failed for '{rule}': {e}")

    # 2. CSS Selector evaluation
    try:
        el = soup.select_one(rule)
        if el:
            # Handle attribute extraction syntax: "img.product-img::attr(src)" or "img[src]"
            if "::attr(" in rule:
                attr_name = rule.split("::attr(")[-1].rstrip(")")
                return el.get(attr_name, "").strip()
            return el.get_text(separator=" ", strip=True)
    except Exception as e:
        logger.debug(f"CSS selector evaluation failed for '{rule}': {e}")

    return None


def execute_custom_rules_on_html(
    html_content: str,
    rules: Dict[str, str],
    url: str = ""
) -> Dict[str, Any]:
    """
    Executes a dictionary of custom extraction rules against raw HTML content.
    Supported rule keys:
      - title_selector
      - price_selector
      - original_price_selector
      - in_stock_selector
      - image_selector
      - price_regex (optional)
    """
    if not html_content or not html_content.strip():
        return {"ok": False, "error": "Empty HTML content provided"}

    soup = BeautifulSoup(html_content, "html.parser")
    try:
        tree = lxml_html.fromstring(html_content)
    except Exception:
        tree = None

    extracted: Dict[str, Any] = {
        "title": None,
        "price": None,
        "original_price": None,
        "in_stock": True,
        "image_url": None,
        "currency": "USD"
    }

    # 1. Extract Title
    title_rule = rules.get("title_selector")
    if title_rule:
        raw_title = extract_field_by_rule(soup, tree, title_rule)
        if raw_title:
            extracted["title"] = raw_title[:300]
    if not extracted["title"]:
        # Fallback to standard og:title or title tag
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            extracted["title"] = og_title["content"].strip()[:300]
        elif soup.title:
            extracted["title"] = soup.title.get_text(strip=True)[:300]

    # 2. Extract Price
    price_rule = rules.get("price_selector")
    if price_rule:
        raw_price_str = extract_field_by_rule(soup, tree, price_rule)
        if raw_price_str:
            clean_p = UniversalPriceSanitizer.parse_numeric_price(raw_price_str)
            if clean_p and clean_p > 0:
                extracted["price"] = clean_p
                # Infer currency symbol
                if "₹" in raw_price_str or "rs." in raw_price_str.lower() or "inr" in raw_price_str.lower():
                    extracted["currency"] = "INR"
                elif "£" in raw_price_str or "gbp" in raw_price_str.lower():
                    extracted["currency"] = "GBP"
                elif "€" in raw_price_str or "eur" in raw_price_str.lower():
                    extracted["currency"] = "EUR"

    # Optional Regex price override (user-supplied pattern -> bounded to keep it from hanging the server)
    price_regex = rules.get("price_regex")
    if price_regex and extracted["price"] is None:
        match = _safe_regex_search(price_regex, html_content)
        if match:
            raw_matched = match.group(1) if match.groups() else match.group(0)
            clean_p = UniversalPriceSanitizer.parse_numeric_price(raw_matched)
            if clean_p and clean_p > 0:
                extracted["price"] = clean_p

    # 3. Extract Original Price (MRP)
    orig_price_rule = rules.get("original_price_selector")
    if orig_price_rule:
        raw_orig_str = extract_field_by_rule(soup, tree, orig_price_rule)
        if raw_orig_str:
            clean_orig = UniversalPriceSanitizer.parse_numeric_price(raw_orig_str)
            if clean_orig and clean_orig > 0:
                extracted["original_price"] = clean_orig

    # 4. Extract In-Stock Status
    stock_rule = rules.get("in_stock_selector")
    if stock_rule:
        raw_stock_str = extract_field_by_rule(soup, tree, stock_rule)
        if raw_stock_str:
            stock_lower = raw_stock_str.lower()
            if any(w in stock_lower for w in ["out of stock", "sold out", "unavailable", "currently unavailable"]):
                extracted["in_stock"] = False
            else:
                extracted["in_stock"] = True

    # 5. Extract Image URL
    image_rule = rules.get("image_selector")
    if image_rule:
        img_val = extract_field_by_rule(soup, tree, image_rule)
        if img_val and (img_val.startswith("http://") or img_val.startswith("https://")):
            extracted["image_url"] = img_val
    if not extracted["image_url"]:
        og_img = soup.find("meta", property="og:image")
        if og_img and og_img.get("content"):
            extracted["image_url"] = og_img["content"].strip()

    return {
        "ok": bool(extracted["price"] is not None and extracted["title"] is not None),
        "data": extracted,
        "extracted_fields_count": sum(1 for v in extracted.values() if v is not None)
    }


async def test_live_custom_rule(url: str, rules: Dict[str, str]) -> Dict[str, Any]:
    """
    Fetches live HTML using the anti-bot cascade and evaluates custom user rules.
    """
    cascade = ScraperCascade()
    # Custom rules run on the raw page HTML (not on parsed product data), so fetch the document itself.
    raw_html, _layer = await cascade.fetch_html(url)
    if not raw_html:
        return {
            "ok": False,
            "error": "Failed to fetch live URL (blocked, unreachable, or not a public http(s) address)."
        }

    # Parsing + selector evaluation is CPU bound; keep it off the event loop.
    return await asyncio.to_thread(execute_custom_rules_on_html, raw_html, rules, url)
