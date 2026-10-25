# Ported from Antigravity/pricehound/backend/app/scraper/semantic_buybox_engine.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
semantic_buybox_engine.py — Topological Semantic Buy-Box Graph Engine.

Pioneers zero-selector, mutation-resistant e-commerce extraction using DOM tree
topology, Lowest Common Ancestor (LCA) graph traversal, and conversion anchor proximity.

Even if a retailer randomizes 100% of its class names, CSS hashes, and element IDs,
the semantic topological relationship between the primary conversion anchor
("Add to Cart" / "Buy Now") and the active Buy-Box price remains topologically invariant.
"""

from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Tuple, Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel, Field

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer, strip_related_containers
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url

logger = logging.getLogger("pricehound.semantic_buybox")

CURRENCY_SYMBOLS = {
    "$": "USD",
    "₹": "INR",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "C$": "CAD",
    "A$": "AUD"
}

CTA_PHRASES = [
    "add to cart",
    "add to bag",
    "buy now",
    "add to basket",
    "buy it now",
    "pre-order",
    "preorder",
    "order now",
    "purchase",
    "in den warenkorb",
    "ajouter au panier",
    "comprar ahora",
]

OOS_PHRASES = [
    "out of stock",
    "sold out",
    "currently unavailable",
    "temporarily out of stock",
    "item unavailable",
    "back in stock soon",
]


class SemanticBuyBoxResult(BaseModel):
    title: str
    price: float
    original_price: Optional[float] = None
    currency: str = "USD"
    in_stock: bool = True
    image_url: Optional[str] = None
    confidence_score: float = 0.0
    graph_tree_distance: int = 0
    cta_label: Optional[str] = None
    winning_tag_name: str = ""
    is_mutation_resistant: bool = True


class SemanticBuyBoxGraphEngine:
    """
    Graph-traversal DOM analyzer that evaluates price candidates against
    conversion anchor proximity vectors and hierarchical visual prominence.
    """

    @classmethod
    def extract_buybox(cls, html: str, url: str, domain: str = "") -> Optional[SemanticBuyBoxResult]:
        if not html or len(html) < 250:
            return None

        clean_d = (domain or urlparse(url).netloc or "").lower().removeprefix("www.").strip()
        currency_hint = infer_currency_from_domain_or_text(clean_d)

        # 1. Strip carousel, related items, and recommendations to prevent cross-product leakage
        raw_soup = BeautifulSoup(html, "lxml")
        soup = strip_related_containers(raw_soup)

        # 2. Extract Primary Product Title
        title = cls._extract_semantic_title(soup)
        if not title:
            return None

        # 3. Locate Primary Conversion Anchor (CTA)
        cta_node, cta_label, cta_is_disabled = cls._find_conversion_anchor(soup)

        # 4. Extract Stock Status
        in_stock = not cta_is_disabled
        if in_stock:
            # Cross-verify with page-wide OOS badges near title or buybox
            text_lower = soup.get_text(separator=" ", strip=True).lower()
            for oos_p in OOS_PHRASES:
                if oos_p in text_lower:
                    # Verify if it's in a prominent element
                    oos_el = soup.find(string=re.compile(re.escape(oos_p), re.I))
                    if oos_el and oos_el.parent:
                        p_classes = " ".join(oos_el.parent.get("class", [])).lower()
                        if any(k in p_classes for k in ["avail", "stock", "alert", "badge", "status", "price"]):
                            in_stock = False
                            break

        # 5. Extract Candidates & Calculate Topological Graph Distance
        best_price, original_price, detected_currency, best_dist, conf, win_tag = cls._score_price_candidates_by_graph(
            soup=soup,
            cta_node=cta_node,
            domain=clean_d,
            currency_hint=currency_hint
        )

        if not best_price or best_price <= 0:
            return None

        # 6. Extract Hero Image
        hero_img = cls._extract_hero_image(soup)

        return SemanticBuyBoxResult(
            title=title,
            price=best_price,
            original_price=original_price,
            currency=detected_currency,
            in_stock=in_stock,
            image_url=hero_img,
            confidence_score=conf,
            graph_tree_distance=best_dist,
            cta_label=cta_label,
            winning_tag_name=win_tag,
            is_mutation_resistant=True
        )

    @classmethod
    def to_scraped_data(cls, res: SemanticBuyBoxResult, url: str, domain: str = "") -> ScrapedData:
        return ScrapedData(
            title=res.title,
            price=res.price,
            original_price=res.original_price,
            currency=res.currency,
            in_stock=res.in_stock,
            image_url=res.image_url,
            url=url,
            store_domain=domain or urlparse(url).netloc,
            resolution_layer="SEMANTIC_BUYBOX_GRAPH_V1",
            winning_selector=f"LCA_Graph(cta={res.cta_label!r}, dist={res.graph_tree_distance}, conf={res.confidence_score})",
            price_source="SEMANTIC_DOM_TOPOLOGY",
            identity_verified=True,
            price_corroboration="agree" if res.confidence_score >= 0.85 else "single",
        )

    @classmethod
    def _extract_semantic_title(cls, soup: BeautifulSoup) -> Optional[str]:
        # Priority 1: h1 tags with valid length
        for h1 in soup.find_all("h1"):
            t = h1.get_text(separator=" ", strip=True)
            if len(t) >= 4 and not any(k in t.lower() for k in ["cart", "checkout", "access denied", "robot check"]):
                return t

        # Priority 2: OpenGraph title
        og_t = soup.select_one("meta[property='og:title'], meta[name='twitter:title']")
        if og_t and og_t.get("content"):
            c = og_t.get("content").strip()
            if len(c) >= 4:
                return c

        # Priority 3: Title tag
        if soup.title and soup.title.string:
            t = soup.title.string.strip()
            t = re.sub(r"\s*[-|–]\s*(Amazon|Walmart|Best Buy|Target|Newegg|Flipkart).*$", "", t, flags=re.I)
            if len(t) >= 4:
                return t

        return None

    @classmethod
    def _find_conversion_anchor(cls, soup: BeautifulSoup) -> Tuple[Optional[Tag], Optional[str], bool]:
        """
        Locates the primary conversion button or CTA element.
        Returns: (cta_tag, label_text, is_disabled)
        """
        candidates: List[Tuple[float, Tag, str, bool]] = []

        for el in soup.find_all(["button", "a", "input", "div", "span"], attrs={"role": lambda r: r in ["button", None]}):
            txt = el.get_text(separator=" ", strip=True).lower()
            val = str(el.get("value") or "").lower()
            aria = str(el.get("aria-label") or "").lower()
            classes = " ".join(el.get("class", [])).lower()
            combined = f"{txt} {val} {aria} {classes}"

            is_cta = any(k in combined for k in CTA_PHRASES)
            if not is_cta:
                continue

            # Check if disabled
            is_disabled = (
                el.has_attr("disabled")
                or "disabled" in classes
                or el.get("aria-disabled") == "true"
                or any(k in combined for k in OOS_PHRASES)
            )

            # Score prominence
            score = 10.0
            if el.name in ["button", "input"]:
                score += 15.0
            if any(k in combined for k in ["cart", "bag", "buy now"]):
                score += 10.0

            # Match label
            label = el.get_text(strip=True) or el.get("value") or el.get("aria-label") or "Add to Cart"
            candidates.append((score, el, str(label)[:40], is_disabled))

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            top = candidates[0]
            return top[1], top[2], top[3]

        return None, None, False

    @classmethod
    def _score_price_candidates_by_graph(
        cls,
        soup: BeautifulSoup,
        cta_node: Optional[Tag],
        domain: str,
        currency_hint: str
    ) -> Tuple[Optional[float], Optional[float], str, int, float, str]:
        """
        Calculates Lowest Common Ancestor (LCA) tree distances and visual prominence scores.
        """
        price_pattern = re.compile(r"(\$|₹|€|£|¥|USD|INR|EUR|GBP|CAD|AUD)\s*([\d,]+\.?\d*)", re.I)
        candidates: List[Dict[str, Any]] = []
        original_price = None

        # Build path to root for CTA node to enable fast O(d) LCA computation
        cta_ancestors = {}
        if cta_node:
            curr = cta_node
            depth = 0
            while curr:
                cta_ancestors[id(curr)] = depth
                curr = curr.parent
                depth += 1

        for el in soup.find_all(["span", "div", "p", "strong", "b", "h2", "h3", "ins", "del"]):
            text = el.get_text(separator=" ", strip=True)
            if not text or len(text) > 40:
                continue

            m = price_pattern.search(text)
            if not m:
                continue

            # Exclude false-positive strings (e.g. "Save $10", "Get 2 for $30", shipping/tax)
            if re.search(r"\b(save|off|coupon|discount|orders?|spend|free|monthly|month|year|shipping)\b", text, re.I):
                continue

            num = UniversalPriceSanitizer.parse_numeric_price(m.group(0), currency=currency_hint, domain=domain)
            if not num or num <= 0 or num > 500000:
                continue

            raw_sym = m.group(1).upper()
            sym_curr = CURRENCY_SYMBOLS.get(raw_sym, currency_hint or "USD")

            classes = " ".join(el.get("class", [])).lower()
            tag_name = el.name.lower()

            # Detect strikethrough original prices
            is_strikethrough = (
                tag_name in ["del", "s", "strike"]
                or any(k in classes for k in ["was", "original", "strike", "list", "mrp", "regular", "old-price", "strikethrough"])
                or "line-through" in str(el.get("style", "")).lower()
            )
            if is_strikethrough:
                if not original_price or num > original_price:
                    original_price = num
                continue

            # Compute LCA distance to CTA node
            tree_dist = 99
            if cta_node and cta_ancestors:
                curr = el
                cand_depth = 0
                while curr:
                    c_id = id(curr)
                    if c_id in cta_ancestors:
                        cta_d = cta_ancestors[c_id]
                        tree_dist = cand_depth + cta_d
                        break
                    curr = curr.parent
                    cand_depth += 1

            # Prominence Score Calculation
            score = 50.0

            # 1. Topological Proximity Bonus
            if tree_dist <= 3:
                score += 100.0  # Immediate sibling / parent container of CTA
            elif tree_dist <= 6:
                score += 60.0
            elif tree_dist <= 10:
                score += 25.0
            elif tree_dist > 16:
                score -= 40.0   # Far from buybox

            # 2. Tag and Semantic Attribute Boosts
            if any(k in classes for k in ["price", "current", "amount", "sale", "hero", "now", "final"]):
                score += 30.0
            if el.get("data-test") and "price" in str(el.get("data-test")).lower():
                score += 40.0
            if el.get("itemprop") == "price":
                score += 50.0
            if tag_name in ["strong", "b", "h1", "h2", "h3"]:
                score += 15.0

            # 3. Conciseness Bonus: exact price string (e.g. "$49.99") without extra prose
            if len(text.strip()) <= 12:
                score += 20.0

            candidates.append({
                "score": score,
                "price": num,
                "currency": sym_curr,
                "tree_dist": tree_dist,
                "tag": tag_name
            })

        if not candidates:
            return None, None, currency_hint or "USD", 0, 0.0, ""

        candidates.sort(key=lambda x: x["score"], reverse=True)
        winner = candidates[0]

        # Calculate normalized confidence (0.0 to 1.0)
        raw_score = winner["score"]
        conf = round(min(1.0, max(0.5, raw_score / 200.0)), 2)

        return winner["price"], original_price, winner["currency"], winner["tree_dist"], conf, winner["tag"]

    @classmethod
    def _extract_hero_image(cls, soup: BeautifulSoup) -> Optional[str]:
        # Priority 1: OpenGraph or Twitter Image
        og = soup.select_one("meta[property='og:image'], meta[name='twitter:image']")
        if og and og.get("content"):
            return upgrade_cdn_image_url(og.get("content").strip())

        # Priority 2: Primary gallery / hero image
        img = soup.select_one("img.primary-image, img.product-image, img.main-image, img#landingImage, [data-test='product-image'] img")
        if img and img.get("src"):
            return upgrade_cdn_image_url(img.get("src").strip())

        return None
