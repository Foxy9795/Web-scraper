"""
selector_memory.py — replay the selector that read this listing's price last time.

`StoreProduct.winning_selector` records how the previous scrape found the price. Most values are descriptive tags
("jsonld:schema.org/Product", "schemer:...") and cannot be replayed, but DOM-derived ones are real CSS selectors:

    css:<selector>          generic buybox reader (BaseStoreParser)
    amazon_dom:<selector>   Amazon parser

Two uses (both advisory, neither can invent a price):

  drift detection   the fresh extraction succeeded via some other path; did the remembered selector still agree?
                    stable  -> same price      drifted -> selector no longer matches (layout changed; the new winning
                    selector is stored by the scheduler, which is the "healing")   conflict -> matches a different price
  fallback          generic extraction found no price at all but the remembered selector still does -> use it
"""
from __future__ import annotations

from typing import Optional

from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import UniversalPriceSanitizer

REPLAYABLE_PREFIXES = ("css:", "amazon_dom:")
STABLE, DRIFTED, CONFLICT = "stable", "drifted", "conflict"
_TOLERANCE = 0.01


def replayable(hint: Optional[str]) -> bool:
    return bool(hint) and hint.startswith(REPLAYABLE_PREFIXES) and len(hint.split(":", 1)[1].strip()) > 0


def replay_price(html: str, hint: Optional[str], currency: str = "USD", domain: str = "") -> Optional[float]:
    """Price read by the remembered selector on this page (skipping carousel/financing/strikethrough nodes), or None."""
    if not replayable(hint) or not html:
        return None
    selector = hint.split(":", 1)[1].strip()
    try:
        soup = BeautifulSoup(html, "lxml")
        elements = soup.select(selector)
    except Exception:  # an invalid selector string must never break a scrape
        return None
    for el in elements:
        if UniversalPriceSanitizer.is_disqualified_node(el) or UniversalPriceSanitizer.is_strikethrough_node(el):
            continue
        price = UniversalPriceSanitizer.parse_numeric_price(el.get_text(strip=True), currency=currency, domain=domain)
        if price and price > 0:
            return float(price)
    return None


def compare(hint_price: Optional[float], price: Optional[float]) -> str:
    if hint_price is None:
        return DRIFTED
    if price and abs(hint_price - price) <= max(0.01, price * _TOLERANCE):
        return STABLE
    return CONFLICT


# ── selector induction ────────────────────────────────────────────────────────────────────────────
import re as _re

MAX_INDUCE_HTML_CHARS = 1_500_000
_DYNAMIC_CLASS_RES = (
    _re.compile(r"^(?:css|sc|jsx|emotion|styled|svelte|astro|chakra|mui|makeStyles)[-_][A-Za-z0-9]{4,}$", _re.I),   # css-1d0jf8e, sc-abc123
    _re.compile(r"^[A-Za-z]{0,3}[-_]?[A-Za-z0-9]*\d[A-Za-z0-9]*[a-z][A-Za-z0-9]*$"),                              # letters+digits mixed, hash-like
    _re.compile(r"^_[A-Za-z0-9_-]{5,}$"),                                                                          # _16fu6t1, _abc_def
    _re.compile(r".*__(?=[A-Za-z]*\d)[A-Za-z0-9]{4,8}$"),                                                         # CSS modules: Price_price__3xk9a (BEM "price__label" has no digit)
    _re.compile(r".*[0-9a-f]{6,}.*", _re.I),
)
_STABLE_ATTRS = ("itemprop", "data-testid", "data-test", "data-qa", "data-test-id", "data-automation-id", "data-hook", "data-at", "data-selenium")
_PRICE_TAGS = ("span", "div", "p", "strong", "b", "ins", "h2", "h3", "h4", "meta", "td", "li", "bdi", "em", "label", "a")


def _is_dynamic_class(cls: str) -> bool:
    if len(cls) > 40:
        return True
    return any(rx.match(cls) for rx in _DYNAMIC_CLASS_RES) and not _re.fullmatch(r"[a-z]+(?:[-_][a-z]+)*", cls)


def _stable_classes(el) -> list:
    classes = el.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    return [c for c in classes if c and not _is_dynamic_class(c)][:3]


def _own_selector_options(el) -> list:
    """Selectors for one element, most specific/stable first."""
    opts = []
    el_id = el.get("id")
    if el_id and not _is_dynamic_class(el_id) and _re.fullmatch(r"[A-Za-z][\w-]*", el_id):
        opts.append(f"#{el_id}")
    for attr in _STABLE_ATTRS:
        val = el.get(attr)
        if val is not None and isinstance(val, str) and len(val) <= 60 and '"' not in val:
            opts.append(f'{el.name}[{attr}="{val}"]' if val else f"{el.name}[{attr}]")
    classes = _stable_classes(el)
    if classes:
        opts.append(el.name + "".join("." + c for c in classes))
        opts.append(el.name + "." + classes[0])
    return opts


def induce_selector(html: str, price: Optional[float], currency: str = "USD", domain: str = "") -> Optional[str]:
    """
    Finds the element that shows `price` on the page and returns a replayable `css:<selector>` for it, or None.
    The selector is only returned if `replay_price` on the SAME html reproduces `price` (round trip), which also guarantees it
    skips carousels / financing / strikethrough nodes. Dynamic (hash-like) class names are never used. Pure and advisory.
    """
    if not html or not price or price <= 0 or len(html) > MAX_INDUCE_HTML_CHARS:
        return None
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        return None

    def same_price(p: Optional[float]) -> bool:
        return bool(p) and abs(p - price) <= max(0.01, price * 0.005)

    candidates = []
    for el in soup.find_all(_PRICE_TAGS):
        if el.name == "meta":
            continue
        text = el.get_text("", strip=True)            # "$" + "59" + ".00" in separate tags reads as "$59.00"
        if not text or len(text) > 40:
            continue
        if len(_re.findall(r"[0-9][0-9.,]*", text)) != 1:
            continue                                  # a wrapper holding several numbers ("$79.00 $59.00") is not the price element
        if any(child.get_text(strip=True) == text for child in el.find_all(True, recursive=False)):
            continue                      # a wrapper around an identical child: prefer the child
        if UniversalPriceSanitizer.is_disqualified_node(el) or UniversalPriceSanitizer.is_strikethrough_node(el):
            continue
        if same_price(UniversalPriceSanitizer.parse_numeric_price(text, currency=currency, domain=domain)):
            candidates.append(el)
        if len(candidates) >= 12:
            break

    for el in candidates:
        own = _own_selector_options(el)
        chain = []
        parent = el.parent
        for _ in range(3):
            if parent is None or parent.name in ("body", "html", "[document]"):
                break
            chain.append(_own_selector_options(parent))
            parent = parent.parent
        attempts = list(own)
        for popts in chain:
            for p_sel in popts[:2]:
                for o_sel in own[:3] or [el.name]:
                    attempts.append(f"{p_sel} {o_sel}")
        seen = set()
        for sel in attempts:
            if sel in seen:
                continue
            seen.add(sel)
            hint = f"css:{sel}"
            if same_price(replay_price(html, hint, currency, domain)):
                return hint
    return None
