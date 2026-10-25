"""What two product titles disagree on, in words a shopper can read (used by the "same product?" suggestions and the discovery progress)."""
import re
from typing import Dict, List, Set

_STOP = {
    "the", "a", "an", "and", "or", "for", "with", "in", "on", "at", "to", "of", "by", "from", "new", "buy", "online", "best", "price", "free", "shipping",
    "edition", "version", "series", "pack", "set", "kit", "includes", "include", "included", "robot", "connection", "wi-fi", "wifi", "gaming", "your", "you", "inch", "in.", "cm", "mm", "gb", "tb", "mb", "w", "v",
}


def _tokens(title: str) -> List[str]:
    out, seen = [], set()
    for t in re.findall(r"[a-z0-9][a-z0-9.+\-]*", (title or "").lower()):
        t = t.strip(".-+")
        if len(t) < 2 or t in _STOP or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def title_differences(mine: str, theirs: str, limit: int = 6) -> Dict[str, List[str]]:
    """Words only in `mine` and words only in `theirs` (original order, no filler words). Empty lists mean the titles use the same words."""
    a, b = _tokens(mine), _tokens(theirs)
    sa: Set[str] = set(a)
    sb: Set[str] = set(b)
    return {"only_here": [t for t in a if t not in sb][:limit], "only_there": [t for t in b if t not in sa][:limit]}


def head_word(title: str) -> str:
    """The first word of a title (usually the brand)."""
    m = re.match(r"\s*([A-Za-z0-9&']+)", title or "")
    return m.group(1).lower() if m else ""


def different_brand_heads(mine: str, theirs: str) -> bool:
    """Both titles open with a different word and neither opening word appears anywhere in the other title: two different makers (ASUS ... vs MSI ...)."""
    ha, hb = head_word(mine), head_word(theirs)
    if not ha or not hb or ha == hb or len(ha) < 3 or len(hb) < 3:
        return False
    return ha not in _tokens(theirs) and hb not in _tokens(mine)
