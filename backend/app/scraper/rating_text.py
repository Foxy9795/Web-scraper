"""Ratings and review counts as a store's search card states them. Unknown stays None: nothing here ever supplies a default."""
import re
from typing import Optional, Tuple

_RATING_RE = re.compile(r"(\d(?:[.,]\d)?)\s*(?:out of|/|von|sur|de|su)\s*5", re.I)
_COUNT_RE = re.compile(r"(\d[\d.,\xa0 ]*\s?[KkMm]?)\s*(?:ratings?|reviews?|customer reviews?|votes?|bewertungen|avis|opiniones|recensioni|beoordelingen)", re.I)
_PAREN_COUNT_RE = re.compile(r"^\(\s*(\d[\d.,]*\s?[KkMm]?)\s*\)$")


def parse_count(text: str) -> Optional[int]:
    """'1,234' -> 1234, '1.2K' -> 1200, '3 M' -> 3000000; None when it is not a plain count."""
    t = (text or "").strip().replace("\xa0", "").replace(" ", "").replace(" ", "")
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)([KkMm])", t)
    if m:
        n = float(m.group(1).replace(",", "."))
        return int(round(n * (1000 if m.group(2) in "Kk" else 1_000_000)))
    t = t.replace(",", "").replace(".", "")
    return int(t) if t.isdigit() and 0 < int(t) < 100_000_000 else None


def rating_and_count(text: str) -> Tuple[Optional[float], Optional[int]]:
    """From text such as '4.5 out of 5 stars. 1,234 reviews': (4.5, 1234). Either may be None."""
    rating = None
    m = _RATING_RE.search(text or "")
    if m:
        try:
            v = float(m.group(1).replace(",", "."))
            rating = v if 0 < v <= 5 else None
        except ValueError:
            rating = None
    count = None
    c = _COUNT_RE.search(text or "")
    if c:
        count = parse_count(c.group(1))
    return rating, count


def card_rating(card) -> Tuple[Optional[float], Optional[int]]:
    """Rating and review count from a card element: aria-labels, alt texts and an itemprop pair, never from guessing."""
    rating, count = None, None
    for el in card.find_all(attrs={"aria-label": True}, limit=60):
        r, c = rating_and_count(str(el.get("aria-label")))
        rating = rating or r
        count = count or c
    for el in card.select("span.a-icon-alt, [class*='star'] [class*='alt']"):
        r, _ = rating_and_count(el.get_text(" ", strip=True))
        rating = rating or r
    rv = card.select_one("[itemprop='ratingValue']")
    if rv is not None and rating is None:
        try:
            v = float(str(rv.get("content") or rv.get_text()).strip().replace(",", "."))
            rating = v if 0 < v <= 5 else None
        except ValueError:
            pass
    cv = card.select_one("[itemprop='reviewCount'], [itemprop='ratingCount']")
    if cv is not None and count is None:
        count = parse_count(str(cv.get("content") or cv.get_text()))
    if count is None and rating is not None:
        for el in card.find_all(["span", "a"], limit=200):
            mm = _PAREN_COUNT_RE.match(el.get_text(strip=True) or "")
            if mm:
                count = parse_count(mm.group(1))
                break
    return rating, count
