"""'Best match' score for a store-search result, from recorded data only.

Signals: how well the title answers the words typed (all words, the phrase as typed), where the store itself listed it, and a rating weighted by how many
people rated it. Anything not stated contributes 0 (never a default rating). Accessories and items without a price sink. The page adds one more signal
that needs the whole result list: how many stores carry the same product (`group_bonus`)."""
import math
import re
from typing import Any, Dict

_WORD = re.compile(r"\w+", re.UNICODE)


def _tokens(text: str) -> list:
    return [t for t in _WORD.findall((text or "").casefold()) if t]


def title_match(title: str, query: str) -> float:
    q = _tokens(query)
    if not q:
        return 0.0
    words = set(_tokens(title))
    missing = sum(1 for t in q if t not in words)
    score = 3.0 if missing == 0 else -3.0 * missing
    if len(q) > 1 and " ".join(q) in " ".join(_tokens(title)):
        score += 2.0                                      # the phrase as typed, in order
    return score


def rating_signal(rating: Any, count: Any) -> float:
    try:
        r = float(rating)
        c = int(count)
    except (TypeError, ValueError):
        return 0.0
    if not (0 < r <= 5) or c <= 0:
        return 0.0
    return (r / 5.0) * math.log10(1 + c)


def group_bonus(stores: int) -> float:
    return 1.5 * math.log(stores) if stores and stores > 1 else 0.0


def relevance(item: Dict[str, Any], query: str) -> float:
    score = title_match(str(item.get("title") or ""), query)
    pos = item.get("store_pos")
    if isinstance(pos, int) and pos > 0:
        score += 1.0 * (1.0 - min(pos, 30) / 30.0)       # the store's own order
    score += rating_signal(item.get("rating"), item.get("review_count"))
    if item.get("kind") == "accessory":
        score -= 10.0
    if not item.get("price"):
        score -= 2.0
    return round(score, 3)
