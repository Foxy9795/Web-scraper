"""
Price provenance witness: proof of WHERE in the fetched document an accepted price was read.

Idea taken from the omni_scraper "cryptographic provenance gate" (SHA-256 of the document plus a verbatim
character-offset witness). Here it is evidence, not a gate: a price that arrived through a store's own JSON API
has no spot in the HTML and simply gets no witness (`None` = could not be located), it is never rejected for that.

A witness is a plain dict so it can be stored as JSON:
  document_sha256  hash of the exact HTML the price was read from
  matched_text     the verbatim characters that spell the price in that document
  char_offset      html[char_offset:char_offset + len(matched_text)] == matched_text
  context          up to 60 characters either side, for a human reading the audit
  near_price_label True when the match sits next to a price-ish key/word (stronger evidence than a bare number)

`verify_witness(html, witness)` re-checks it against a document, so a stored witness can be audited later.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Dict, List, Optional

MAX_DOCUMENT_CHARS = 3_000_000
CONTEXT_CHARS = 60
_LABEL_RE = re.compile(r"price|amount|offer|sale|now|cost|mrp|\"p\"|[$€£¥₹]", re.IGNORECASE)


def document_sha256(html: str) -> str:
    return hashlib.sha256(html.encode("utf-8", errors="replace")).hexdigest()


def _spellings(price: float) -> List[str]:
    """Ways a store writes `price` in markup, most specific first. Never rounds the value to something else."""
    cents = round(price * 100)
    if cents % 100 == 0:
        whole = f"{cents // 100}"
        grouped = f"{cents // 100:,}"
        forms = [f"{grouped}.00", f"{whole}.00", grouped, whole]
    else:
        two = f"{cents / 100:.2f}"
        grouped = f"{cents / 100:,.2f}"
        forms = [grouped, two]
        if two.endswith("0"):
            forms.append(two[:-1])          # 12.50 written as 12.5
    seen, out = set(), []
    for f in forms:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def build_price_witness(html: Optional[str], price: Optional[float], currency: Optional[str] = None) -> Optional[Dict]:
    """Locate `price` in `html`. Returns the witness dict, or None when the document does not spell it out."""
    if not html or price is None or price <= 0:
        return None
    doc = html[:MAX_DOCUMENT_CHARS]
    best = None
    for spelling in _spellings(float(price)):
        # digit boundaries on both sides: "49.99" must not match inside "149.995" or "2049.99"
        pattern = re.compile(r"(?<![\d.,])" + re.escape(spelling) + r"(?![\d]|[.,]\d)")
        for m in pattern.finditer(doc):
            start, end = m.start(), m.end()
            window = doc[max(0, start - 40):start]
            labelled = bool(_LABEL_RE.search(window))
            cand = (labelled, -start, start, end, spelling)
            if best is None or cand[:2] > best[:2]:
                best = cand
            if labelled:
                break
        if best is not None and best[0]:
            break
    if best is None:
        return None
    labelled, _, start, end, spelling = best
    return {
        "document_sha256": document_sha256(doc),
        "matched_text": doc[start:end],
        "char_offset": start,
        "context": doc[max(0, start - CONTEXT_CHARS):end + CONTEXT_CHARS],
        "near_price_label": labelled,
        "currency": currency,
    }


def verify_witness(html: Optional[str], witness: Optional[Dict]) -> bool:
    """True only if `html` is the same document and still shows the matched text at the recorded offset."""
    if not html or not witness:
        return False
    try:
        doc = html[:MAX_DOCUMENT_CHARS]
        if document_sha256(doc) != witness["document_sha256"]:
            return False
        off, text = int(witness["char_offset"]), str(witness["matched_text"])
        return bool(text) and off >= 0 and doc[off:off + len(text)] == text
    except (KeyError, TypeError, ValueError):
        return False


def witness_to_json(witness: Optional[Dict]) -> Optional[str]:
    return json.dumps(witness, ensure_ascii=False, separators=(",", ":")) if witness else None


def witness_from_json(raw: Optional[str]) -> Optional[Dict]:
    if not raw:
        return None
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except (TypeError, ValueError):
        return None
