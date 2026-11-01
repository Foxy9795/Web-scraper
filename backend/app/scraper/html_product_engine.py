"""
Consensus HTML product extractor.

Runs every independent extractor on the same page, scores candidates,
and merges complementary fields so a weak JSON-LD title can still be
paired with a buy-box price, image, SKU, or stock signal from another source.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.scraper.adaptive_locator import adaptive_locator
from app.scraper.base_parser import BaseStoreParser, ScrapedData
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.stock_signals import page_says_unavailable
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor
from app.scraper.schemer_extractor import schemer_extractor

logger = logging.getLogger("pricehound.html_product_engine")

_SOURCE_WEIGHT = {
    "jsonld": 28,
    "parser": 20,
    "embedded": 18,
    "resilient": 12,
    "adaptive": 10,
    "schemer": 8,
}

_OOS_SELECTORS = (
    "[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], "
    ".out-of-stock, #outOfStock, #outOfStock_feature_div, "
    "[data-testid='oos-badge'], #availability .a-color-state, "
    "[data-testid='buybox'] .out-of-stock"
)

_OOS_PHRASES = (
    "out of stock",
    "sold out",
    "currently unavailable",
    "currently out of stock",
    "get in-stock alert",
    "we don't know when or if this item will be back in stock",
    "sorry, this item is out of stock",
    "this product is currently unavailable",
    "derzeit nicht verfügbar",
    "nicht vorrätig",
)


def extract_from_html(
    html: str,
    url: str,
    domain: str = "",
    parser: Optional[BaseStoreParser] = None,
) -> Optional[ScrapedData]:
    if not html:
        return None

    domain = (domain or urlparse(url).netloc or "").lower().removeprefix("www.").strip()
    candidates: List[Tuple[str, ScrapedData]] = []

    def _add(source: str, data: Optional[ScrapedData]) -> None:
        if not data:
            return
        if not ((data.price and data.price > 0) or data.is_member_only or (data.title and not data.in_stock)):
            return
        if data.title and len(data.title.strip()) < 2 and not data.price:
            return
        candidates.append((source, data))

    try:
        _add("jsonld", extract_schema_jsonld(html, url))
    except Exception as exc:
        logger.debug("jsonld extractor failed: %s", exc)

    try:
        _add("embedded", EmbeddedStateExtractor.extract(html, url, domain))
    except Exception as exc:
        logger.debug("embedded extractor failed: %s", exc)

    # DOM-reading extractors see the page WITHOUT related-product / carousel / financing containers: a price printed
    # in "You may also like" belongs to a different product. (JSON-LD and embedded state are read from the full page.)
    try:
        from bs4 import BeautifulSoup
        from app.scraper.price_sanitizer import strip_hidden_nodes, strip_related_containers
        dom_html = str(strip_hidden_nodes(strip_related_containers(BeautifulSoup(html, "lxml"))))
    except Exception as exc:
        logger.debug("related-container stripping failed: %s", exc)
        dom_html = html

    try:
        _add("resilient", ResilientSchemaExtractor.extract_all_metadata(dom_html, url, domain))
    except Exception as exc:
        logger.debug("resilient extractor failed: %s", exc)

    if parser is not None:
        try:
            _add("parser", parser.parse(dom_html, url))
        except Exception as exc:
            logger.debug("store parser failed: %s", exc)

    try:
        _add("adaptive", adaptive_locator.extract_product_data(dom_html, url, domain))
    except Exception as exc:
        logger.debug("adaptive locator failed: %s", exc)

    try:
        _add("schemer", schemer_extractor.extract(dom_html, url, domain))
    except Exception as exc:
        logger.debug("schemer extractor failed: %s", exc)

    if not candidates:
        return None

    scored = [(source, data, _score(source, data, url, candidates)) for source, data in candidates]
    scored.sort(key=lambda item: item[2], reverse=True)
    winner_source, winner, _ = scored[0]
    merged = _merge_fields(winner, [data for _, data in candidates])
    majority = cluster_prices([data for _, data in candidates])
    if majority and merged.price and abs(merged.price - majority) > 0.05:
        # votes count each ORIGIN once: JSON-LD read by three extractors is one witness, not three
        votes_majority = len({_origin(src, item) for src, item in candidates if item.price and abs(item.price - majority) <= 0.02})
        votes_winner = len({_origin(src, item) for src, item in candidates if item.price and abs(item.price - merged.price) <= 0.02})
        # only a STRICT majority over the winner's own price overrides it; a tie keeps the winner (it was not a coin flip for the cheaper one)
        if votes_majority >= 2 and votes_majority > votes_winner:
            merged.price = majority
            # the stored provenance must describe where THIS price came from, not the extractor whose price lost
            donor = next((item for _, item, _s in scored if item.price and abs(item.price - majority) <= 0.02), None)
            if donor is not None:
                merged.resolution_layer = donor.resolution_layer or merged.resolution_layer
                merged.winning_selector = donor.winning_selector or merged.winning_selector
                merged.price_source = donor.price_source or merged.price_source
    merged = _apply_stock_overlay(html, merged, candidates)
    if not merged.resolution_layer:
        merged.resolution_layer = f"CONSENSUS_{winner_source.upper()}"
    if not merged.winning_selector:
        merged.winning_selector = f"consensus:{winner_source}"
    if not merged.url:
        merged.url = url
    if not merged.store_domain:
        merged.store_domain = domain
    if merged.price and merged.price > 0 and not merged.original_price:
        merged.original_price = merged.price
    return merged


def _origin(source: str, data: ScrapedData) -> str:
    """Where a candidate's price was really read from. The adaptive and resilient extractors start by reading the page's JSON-LD (or embedded state) themselves, so they would otherwise
    count as independent witnesses of the same block."""
    layer = f"{data.resolution_layer or ''} {data.winning_selector or ''}".lower()
    if "jsonld" in layer or "json-ld" in layer or "ld+json" in layer:
        return "jsonld"
    if "next_data" in layer or "nextjs" in layer or "embedded" in layer or "nuxt" in layer:
        return "embedded"
    return source


def _score(source: str, data: ScrapedData, url: str, all_candidates: List[Tuple[str, ScrapedData]]) -> float:
    score = float(_SOURCE_WEIGHT.get(source, 5))
    if data.price and data.price > 0:
        score += 50
        if 1.0 <= data.price <= 100000:
            score += 8
    if data.title and len(data.title.strip()) >= 4:
        score += 12 + min(len(data.title.strip()), 80) / 8.0
        junk = data.title.strip().lower()
        if junk in {"tracked product", "product", "search results"}:
            score -= 20
    if data.image_url:
        score += 8
    if data.original_price and data.price and data.original_price > data.price:
        score += 4
    if data.sku or data.gtin:
        score += 5
    if data.rating:
        score += 2
    if data.in_stock and data.price:
        score += 4
    if not data.in_stock and source == "parser":
        score += 6

    url_l = (url or "").lower()
    ident = (data.sku or data.gtin or "").lower()
    if ident and ident in url_l:
        score += 18

    if data.price and data.price > 0:
        own_origin = _origin(source, data)
        agreeing_origins = set()
        for other_source, other in all_candidates:
            if other_source == source or not other.price:
                continue
            other_origin = _origin(other_source, other)
            if other_origin != own_origin and abs(other.price - data.price) <= max(0.02, data.price * 0.01):
                agreeing_origins.add(other_origin)       # two extractors that both read the page's JSON-LD agree with each other by construction: that is one witness
        score += len(agreeing_origins) * 22
    return score


def _title_tokens(title: Optional[str]) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(t) > 1}


def _title_similarity(a: Optional[str], b: Optional[str]) -> float:
    ta, tb = _title_tokens(a), _title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def vote_title(current: Optional[str], titles: List[Optional[str]], domain: str = "") -> Optional[str]:
    """
    The title most extractors agree on. Generic page titles ("Home", the store name, "Tracked Product") never win, and a longer
    title does NOT beat a shorter one just for being longer (breadcrumbs and marketing strings are longer). The winner's own
    title is kept unless it is generic or clearly disagrees with the majority.
    """
    from app.scraper.trust import is_generic_title

    real = [t.strip() for t in titles if t and t.strip() and not is_generic_title(t, domain)]
    if not real:
        return current
    support = {t: sum(1 for o in real if _title_similarity(t, o) >= 0.6) for t in real}
    best_support = max(support.values())
    if current and not is_generic_title(current, domain) and support.get(current.strip(), 0) >= best_support:
        return current
    if current and not is_generic_title(current, domain) and best_support < 2:
        return current                       # nobody agrees on anything better: keep the winner's own title
    # most supported; ties go to the earliest in extraction order (JSON-LD first)
    return max(real, key=lambda t: support[t])


def vote_original_price(price: Optional[float], current: Optional[float], candidates: List[Optional[float]]) -> Optional[float]:
    """
    List price: the winner's own value if it is sane, otherwise a value at least TWO extractors agree on. Never the largest value
    seen (that turned one stray 'was' number into an invented discount) and never > 10x the price.
    """
    if not price or price <= 0:
        return None

    def sane(v: Optional[float]) -> bool:
        return bool(v) and price < v <= price * 10

    if sane(current):
        return current
    agreed: dict = defaultdict(int)
    for v in candidates:
        if sane(v):
            agreed[round(v, 2)] += 1
    for v, n in sorted(agreed.items(), key=lambda kv: (-kv[1], kv[0])):
        if n >= 2:
            return v
    return None


def _merge_fields(winner: ScrapedData, pool: List[ScrapedData]) -> ScrapedData:
    from app.scraper.trust import PAGE_DOM
    merged = ScrapedData(
        title=winner.title,
        price_source=winner.price_source or PAGE_DOM,
        price=winner.price,
        original_price=winner.original_price,
        currency=winner.currency or "USD",
        in_stock=winner.in_stock,
        in_stock_known=winner.in_stock_known,
        is_member_only=winner.is_member_only,
        gated_notice=winner.gated_notice,
        image_url=winner.image_url,
        image_candidates=list(winner.image_candidates or []),
        rating=winner.rating,
        review_count=winner.review_count,
        url=winner.url,
        resolved_url=winner.resolved_url,
        store_domain=winner.store_domain,
        resolution_layer=winner.resolution_layer,
        winning_selector=winner.winning_selector,
        brand=winner.brand,
        gtin=winner.gtin,
        sku=winner.sku,
        description=winner.description,
    )

    from app.scraper.offer_details import OFFER_DETAIL_FIELDS
    for field_name in OFFER_DETAIL_FIELDS:      # offer details: the winner's, else the first extractor that states it
        value = getattr(winner, field_name, None)
        if value is None:
            value = next((getattr(o, field_name) for o in pool if getattr(o, field_name, None) is not None), None)
        setattr(merged, field_name, value)
    merged.title = vote_title(merged.title, [o.title for o in pool], merged.store_domain or "")
    merged.original_price = vote_original_price(merged.price, merged.original_price, [o.original_price for o in pool])
    # NOTE: a missing price is never filled from another extractor: the winner is chosen partly BECAUSE it has a price, so a
    # priceless winner is a gated / out-of-stock listing, and borrowing a number for it would invent one.

    for other in pool:
        if not merged.image_url and other.image_url:
            merged.image_url = other.image_url
        for img in other.image_candidates or []:
            if img and img not in merged.image_candidates:
                merged.image_candidates.append(img)
        if merged.image_url and merged.image_url not in merged.image_candidates:
            merged.image_candidates.insert(0, merged.image_url)

        merged.sku = merged.sku or other.sku
        merged.gtin = merged.gtin or other.gtin
        merged.brand = merged.brand or other.brand
        merged.description = merged.description or other.description
        if merged.rating is None and other.rating is not None:
            merged.rating = other.rating
        if merged.review_count is None and other.review_count is not None:
            merged.review_count = other.review_count
        merged.is_member_only = merged.is_member_only or other.is_member_only
        merged.gated_notice = merged.gated_notice or other.gated_notice
        if other.resolved_url and not merged.resolved_url:
            merged.resolved_url = other.resolved_url

    return merged


def _apply_stock_overlay(
    html: str,
    data: ScrapedData,
    candidates: List[Tuple[str, ScrapedData]],
) -> ScrapedData:
    """
    Cheap structured data often advertises InStock while the buy box is empty. Flip to out-of-stock only on
    strong evidence: the store parser says so, an explicit out-of-stock element is present, or an out-of-stock
    phrase appears on a page that has no add-to-cart control at all. A phrase alone is NOT enough: size pickers,
    "notify me when back in stock" widgets and recommendation carousels routinely contain those words on
    perfectly purchasable pages.
    """
    parser_oos = next((item for src, item in candidates if src == "parser" and item.in_stock is False), None)
    if parser_oos is not None:
        data.in_stock = False
        if parser_oos.price is None:
            data.price = None
            data.original_price = None
        return data

    try:
        soup = BeautifulSoup(html, "lxml")
        selector_hit = soup.select_one(_OOS_SELECTORS) is not None
    except Exception:
        soup, selector_hit = None, False
    if selector_hit:
        data.in_stock = False
        return data

    if soup is not None and page_says_unavailable(soup, _OOS_PHRASES):
        data.in_stock = False
    return data

def cluster_prices(candidates: List[ScrapedData]) -> Optional[float]:
    buckets: dict[float, int] = defaultdict(int)
    for item in candidates:
        if item.price and item.price > 0:
            key = round(item.price, 2)
            buckets[key] += 1
    if not buckets:
        return None
    return max(buckets.items(), key=lambda kv: (kv[1], -kv[0]))[0]
