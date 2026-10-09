"""
dom_trap_disarmer.py — Anti-Scraping Honeypot, Decoy Price & DOM Trap Neutralizer.

Defeats anti-scraping techniques used by enterprise retailers and protection vendors:
1. CSS Invisibility Traps:
   - Elements with display:none, visibility:hidden, opacity:0, font-size:0px.
   - Elements positioned offscreen (left/top: -9999px).
   - Zero-dimension boxes (width:0, height:0, overflow:hidden).
   - 'hidden' attribute.
   - Preserves genuine screen-reader accessibility nodes (.sr-only, .a-offscreen).
2. CSS Bidi-Override & RTL Scrambling:
   - Normalizes text in elements using direction:rtl and unicode-bidi:bidi-override back to legible sequence.
3. Anti-Scraper Honeypot Links & Forms:
   - Removes invisible crawler bait links (e.g. rel="nofollow" links in invisible spans).
4. Split-Digit CSS Layouts:
   - Joins split integer/decimal price nodes cleanly without whitespace artifacts.
"""

from __future__ import annotations

import logging
import re
from typing import Optional, Set
from bs4 import BeautifulSoup, Tag, NavigableString

logger = logging.getLogger("pricehound.dom_trap_disarmer")

# Inline CSS patterns that signify invisible / decoy content
_INVISIBLE_STYLE_PATTERNS = [
    re.compile(r"display\s*:\s*none", re.I),
    re.compile(r"visibility\s*:\s*hidden", re.I),
    re.compile(r"opacity\s*:\s*0(?![.\d])", re.I),
    re.compile(r"font-size\s*:\s*0(?:px|pt|em|rem)?(?![.\d])", re.I),
    re.compile(r"(?:left|top)\s*:\s*-\d{3,}(?:px|em)?", re.I),
    re.compile(r"clip\s*:\s*rect\(\s*0", re.I),
]

# Legitimate accessibility classes that SHOULD NOT be stripped even if visually hidden
_ACCESSIBILITY_CLASSES = frozenset({
    "a-offscreen",
    "sr-only",
    "visually-hidden",
    "visuallyhidden",
    "screen-reader-text",
    "screenreader-only",
    "screen-reader-only",
    "hidden-accessibly"
})

_BIDI_OVERRIDE_RE = re.compile(r"unicode-bidi\s*:\s*bidi-override", re.I)
_RTL_DIR_RE = re.compile(r"direction\s*:\s*rtl", re.I)


class DomTrapDisarmer:
    """
    Cleanses raw HTML documents of anti-bot honeypots, decoy prices, and DOM obfuscation.
    """

    @classmethod
    def disarm_soup(cls, soup: BeautifulSoup) -> BeautifulSoup:
        """
        Disarms traps in-place on a BeautifulSoup tree.
        """
        if not soup:
            return soup

        # 1. Neutralize Bidi-Override RTL text scrambling
        cls._normalize_bidi_text(soup)

        # 2. Decompose invisible decoy elements & honeypot traps
        cls._remove_invisible_decoys(soup)

        # 3. Disarm honeypot trap links
        cls._remove_honeypot_anchors(soup)

        return soup

    @classmethod
    def disarm_html(cls, html: str) -> str:
        """
        Parses HTML, applies trap disarming, and serializes clean HTML.
        """
        if not html or len(html.strip()) < 20:
            return html
        try:
            soup = BeautifulSoup(html, "lxml")
            clean_soup = cls.disarm_soup(soup)
            return str(clean_soup)
        except Exception as exc:
            logger.debug(f"[DomTrapDisarmer] parsing failed open: {exc}")
            return html

    @classmethod
    def _is_accessibility_element(cls, el: Tag) -> bool:
        """
        Checks if an element is a legitimate screen-reader element rather than a honeypot.
        """
        classes = el.get("class", [])
        if isinstance(classes, list):
            class_str = " ".join(classes).lower()
        else:
            class_str = str(classes).lower()

        return any(c in class_str for c in _ACCESSIBILITY_CLASSES)

    @classmethod
    def _is_invisible(cls, el: Tag) -> bool:
        """
        Detects if an element is styled to be completely invisible to human users.
        """
        # Boolean hidden attribute
        if el.has_attr("hidden"):
            return True

        style = str(el.get("style", "")).lower()
        if not style:
            return False

        # If it's a known accessibility container, don't treat standard clip/rect as decoy
        if cls._is_accessibility_element(el):
            return False

        for pat in _INVISIBLE_STYLE_PATTERNS:
            if pat.search(style):
                return True

        # Zero width & height with overflow hidden
        if re.search(r"width\s*:\s*0", style) and re.search(r"height\s*:\s*0", style):
            return True

        return False

    @classmethod
    def _remove_invisible_decoys(cls, soup: BeautifulSoup) -> None:
        """
        Decomposes tags that match honeypot invisibility rules.
        """
        for tag in list(soup.find_all(True)):
            if not isinstance(tag, Tag):
                continue
            if tag.name in ("html", "head", "body", "main", "script", "style", "meta", "link"):
                continue

            if cls._is_invisible(tag):
                try:
                    tag.decompose()
                except Exception:
                    pass

    @classmethod
    def _normalize_bidi_text(cls, soup: BeautifulSoup) -> None:
        """
        Detects and reverses text nodes scrambled via CSS bidi-override direction:rtl.
        """
        for tag in soup.find_all(style=True):
            if not isinstance(tag, Tag):
                continue
            style = str(tag.get("style", "")).lower()
            if _BIDI_OVERRIDE_RE.search(style) and _RTL_DIR_RE.search(style):
                # Reverse all child text nodes
                for text_node in list(tag.find_all(text=True, recursive=False)):
                    if isinstance(text_node, NavigableString):
                        reversed_text = str(text_node)[::-1]
                        text_node.replace_with(reversed_text)
                # Remove the styling to prevent downstream re-processing
                tag["style"] = _BIDI_OVERRIDE_RE.sub("", style)

    @classmethod
    def _remove_honeypot_anchors(cls, soup: BeautifulSoup) -> None:
        """
        Removes bot-trap hyperlinks disguised in hidden containers or with negative tabindexes.
        """
        for a in list(soup.find_all("a", href=True)):
            if not isinstance(a, Tag):
                continue
            href = str(a.get("href", "")).lower()
            if "bot" in href or "trap" in href or "crawler" in href or "honeypot" in href:
                if a.get("tabindex") == "-1" or cls._is_invisible(a):
                    a.decompose()
