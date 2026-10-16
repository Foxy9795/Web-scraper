"""
GTIN (UPC / EAN / ISBN-13 / GTIN-14) validation.

A barcode is the strongest identity evidence there is, so `services/matching.py` treats an exact GTIN match as confidence 1.0. That is only safe
if the value really is a GTIN. Pages put store SKUs, internal ids, "0000000000000" or truncated numbers in their gtin fields; matching on those would
merge unrelated products. `valid_gtin` accepts a value only when it has a legal length (8, 12, 13 or 14 digits), a correct GS1 check digit and is
not one repeated digit. (Idea taken from the Terminal folder's `entity_rosetta.BarcodeValidator`, extended to GTIN-8/14 and zero-padded equivalents.)
"""

from __future__ import annotations

import re
from typing import List, Optional

_VALID_LENGTHS = (8, 12, 13, 14)


def _check_digit_ok(digits: str) -> bool:
    """GS1 mod-10: from the digit before the check digit going left, weights 3,1,3,1...; the check digit makes the total a multiple of 10."""
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def valid_gtin(raw: Optional[str]) -> Optional[str]:
    """The GTIN as plain digits when `raw` is a real one, else None. Spaces/hyphens are ignored; anything else non-numeric is rejected."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or re.search(r"[^\d\s\-]", text):
        return None
    digits = re.sub(r"[\s\-]", "", text)
    if len(digits) not in _VALID_LENGTHS or len(set(digits)) == 1:
        return None
    return digits if _check_digit_ok(digits) else None


def gtin_variants(gtin: str) -> List[str]:
    """Every written form of the same barcode: a UPC-A (12) is the EAN-13 with one leading zero and the GTIN-14 with two. GTIN-8 stands alone."""
    if len(gtin) == 8:
        return [gtin]
    g14 = gtin.zfill(14)
    forms = [g14]
    for length in (13, 12):
        if g14[: 14 - length].strip("0") == "":
            forms.append(g14[14 - length:])
    return forms
