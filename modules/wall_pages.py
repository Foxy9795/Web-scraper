"""
Is the page a store handed back a wall (human check, bot block, maintenance/closed notice) rather than a page that merely lacks a price?

Used by the coverage harness and its analysis to label a store BLOCKED when every page it read was a wall, instead of NO_PRICE ("the extractor
failed on a real page"). Evidence only, from the page itself: it reuses the cascade's own detection (the challenge-title list, the interstitial
catalogue, the response classifier, the wall fingerprinter) and adds the few self-announcing notices those do not cover. A page that proves it is a
product (priced Product JSON-LD, or any product evidence) is never a wall. Nothing here fetches anything or works around anything.
"""
import re
from typing import Optional

from app.scraper import wall_vendor
from app.scraper.antibot_detector import interstitial_wall
from app.scraper.cascade_helpers import _HUMAN_CHECK_TITLE, is_challenge_page
from app.scraper.page_type import has_priced_product_jsonld, has_product_evidence
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")
# Notices a store shows INSTEAD of its pages (title or the page's only text).
_MAINTENANCE_RE = re.compile(r"\bmaintenance\b|manuten[cç][aã]o|\bwartungsarbeiten\b|\bonderhoud\b|\bmaintenance en cours\b|temporarily (?:closed|unavailable)|site is (?:down|closed)", re.I)
_BLOCK_NOTICE_RE = re.compile(
    r"request not allowed|we(?:'|’)ve noticed some unusual activity|unidentified,? automated traffic|automated (?:access|traffic) (?:is|has been) (?:not allowed|blocked|detected)"
    r"|access (?:to this page )?(?:is )?denied|you (?:have been|were) blocked|your request has been blocked", re.I)
_MAX_NOTICE_TEXT = 1500   # a wall notice is short; a page with a real amount of text around a stray phrase is not one


def visible_text(html: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", _SCRIPT_STYLE_RE.sub(" ", html or ""))).strip()


def wall_page_reason(html: str) -> Optional[str]:
    """A short reason string when the page is a wall / maintenance notice, else None."""
    if not html or len(html.strip()) < 30:
        return None
    head = html[:600_000]
    if has_priced_product_jsonld(head) or has_product_evidence(head):
        return None
    title_m = _TITLE_RE.search(head)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else ""
    if _HUMAN_CHECK_TITLE.search(title.lower()):
        return f"human check page (title: {title[:50]})"
    wall = interstitial_wall(head)
    if wall:
        return f"interstitial: {wall['provider']}"
    text = visible_text(head)
    if len(text) <= _MAX_NOTICE_TEXT or (title and _MAINTENANCE_RE.search(title)):
        if _MAINTENANCE_RE.search(title) or (len(text) <= _MAX_NOTICE_TEXT and _MAINTENANCE_RE.search(text)):
            return f"maintenance / closed notice ({(title or text)[:50]})"
        if _BLOCK_NOTICE_RE.search(text):
            return f"block notice ({text[:50]})"
    category = ResponseClassifier.classify(200, head, {}, url="").category
    if category in (ResponseCategory.CAPTCHA_CHALLENGE, ResponseCategory.SOFT_BLOCK):
        return f"classifier: {category.value}"
    if len(text) < 100 and "/akam/" in head and re.search(r'name=["\']robots["\'][^>]*noindex', head, re.I):
        return "Akamai bot-manager shell (no content, noindex)"
    if is_challenge_page(head) and len(head.strip()) >= 400:
        vendor = wall_vendor.detect(head)
        return "challenge page" + ("" if vendor == wall_vendor.UNKNOWN else f" ({vendor})")
    return None
