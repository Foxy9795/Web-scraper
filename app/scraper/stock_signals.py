"""
Text-based out-of-stock evidence that does not trust hidden markup.

Many stores ship a hidden "This product is currently unavailable, sign up to be notified" template (and "Sold out" badges for
other variants) on every product page. Matching those phrases against `soup.get_text()` marks a purchasable product as sold out
and, worse, used to delete its price. A phrase counts only when it is in visible text AND the page offers no active
add-to-cart control.
"""
import re
from typing import Iterable

from bs4 import BeautifulSoup, NavigableString, Tag

_ADD_TO_CART_RE = re.compile(r"add[\s_-]*to[\s_-]*(?:cart|bag|basket|trolley)|buy[\s_-]*now", re.I)
_HIDDEN_CLASSES = frozenset({"hidden", "d-none", "hide", "is-hidden", "invisible", "display-none", "u-hidden", "visually-hidden-input"})
_HIDDEN_STYLE_RE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
_SKIP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})
_MAX_ANCESTORS = 8


def _is_hidden(el: Tag) -> bool:
    attrs = el.attrs or {}
    if "hidden" in attrs or str(attrs.get("aria-hidden", "")).lower() == "true":
        return True
    if _HIDDEN_STYLE_RE.search(str(attrs.get("style", ""))):
        return True
    classes = attrs.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    return any(c.lower() in _HIDDEN_CLASSES for c in classes)


def _hidden_in_ancestry(node) -> bool:
    depth = 0
    parent = node.parent
    while parent is not None and depth < _MAX_ANCESTORS:
        if getattr(parent, "name", None) in _SKIP_TAGS or (isinstance(parent, Tag) and _is_hidden(parent)):
            return True
        parent = parent.parent
        depth += 1
    return False


def has_active_purchase_control(soup: BeautifulSoup) -> bool:
    """True when a visible, enabled add-to-cart / buy-now button exists."""
    for el in soup.find_all(["button", "input", "a"]):
        label = " ".join(filter(None, [el.get_text(" ", strip=True), str(el.get("value", "")), str(el.get("aria-label", ""))]))
        if not _ADD_TO_CART_RE.search(label):
            continue
        attrs = el.attrs or {}
        if "disabled" in attrs or str(attrs.get("aria-disabled", "")).lower() == "true":
            continue
        if _is_hidden(el) or _hidden_in_ancestry(el):
            continue
        return True
    return False


def visible_text_contains(soup: BeautifulSoup, phrases: Iterable[str]) -> bool:
    """True when any phrase appears in a text node that is not inside a hidden element, script, style or template."""
    needles = [p.lower() for p in phrases]
    for node in soup.find_all(string=True):
        if not isinstance(node, NavigableString):
            continue
        text = str(node).lower()
        if not any(n in text for n in needles):
            continue
        if not _hidden_in_ancestry(node):
            return True
    return False


# Visible "not purchasable yet" wording. Only trusted when the page offers no active add-to-cart (a hidden template or another variant can carry it).
NOT_YET_PHRASES = (
    "notify me",
    "notify me when this product is in stock",
    "notify me when in stock",
    "notify me when back in stock",
    "email me when in stock",
    "email me when back in stock",
    "email me when available",
    "available soon",
    "coming soon",
    "currently unavailable",
    "temporarily unavailable",
    "out of stock",
    "sold out",
)


_GENERIC_OOS_PHRASES = frozenset({"out of stock", "sold out", "currently unavailable", "temporarily unavailable"})


def page_says_not_yet_available(soup: BeautifulSoup) -> bool:
    """A visible "Available soon / Notify me" call to action and nothing that can be added to a cart: the price shown is not an offer to buy."""
    # Only coming-soon / notify-me wording: generic "out of stock" and "sold out" text also appears for other variants and related products,
    # so it must not by itself override a product the markup says is in stock.
    return page_says_unavailable(soup, [p for p in NOT_YET_PHRASES if p not in _GENERIC_OOS_PHRASES])


def page_says_unavailable(soup: BeautifulSoup, phrases: Iterable[str]) -> bool:
    """Out-of-stock wording is visible AND nothing on the page can be added to a cart."""
    phrases = list(phrases)
    if not visible_text_contains(soup, phrases):
        return False
    return not has_active_purchase_control(soup)


_STATUS_FIELD_RE = re.compile(r'"marketingStatus"\s*:\s*"(temporarily unavailable|discontinued|out of stock|sold out|end of life|unavailable)"', re.I)
_INVENTORY_META_ZERO_RE = re.compile(r'<meta\s+name=["\']inventory["\']\s+content=["\']0["\']', re.I)


def data_says_unavailable(html: str) -> bool:
    """A store's OWN status field (Lenovo: `"marketingStatus":"Temporarily Unavailable"` together with `<meta name="inventory" content="0">`) says the product cannot be bought,
    while the page's static schema.org block still says InStock (it is written once and never updated). Needs a non-empty status value; a null one says nothing."""
    if not html:
        return False
    return bool(_STATUS_FIELD_RE.search(html)) and bool(_INVENTORY_META_ZERO_RE.search(html))
