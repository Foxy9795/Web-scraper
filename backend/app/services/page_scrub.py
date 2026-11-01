"""Removes the owner's personal data from a store page BEFORE it is written to disk.

The extension sends the whole rendered page of every tracked product the owner opens, and the page of a logged-in shopper carries the shopper: "Hello, <name>" in the account menu, the
delivery PIN / ZIP line, CSRF and other session tokens in hidden inputs and meta tags, and sometimes an e-mail address. Measured on 110 saved pages (second Opus review, 2026-11-01): 3 had a
greeting with a name, 9 a PIN / ZIP, 49 a CSRF token, 1 an e-mail address. None of that is needed to read a price, so the saved copy never contains it. The scrub changes only those spans and
never touches prices, titles, structured data or stock wording (tests/test_page_scrub.py checks a page's extracted price is the same before and after).
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){1,4}")
_SECRET_NAME = r"[^\"']*(?:csrf|xsrf|token|nonce|authenticity|session|sid)[^\"']*"
_INPUT_NAME_FIRST = re.compile(r"(<input\b[^>]*?\bname=[\"']" + _SECRET_NAME + r"[\"'][^>]*?\bvalue=[\"'])[^\"']*([\"'])", re.I)
_INPUT_VALUE_FIRST = re.compile(r"(<input\b[^>]*?\bvalue=[\"'])[^\"']*([\"'][^>]*?\bname=[\"']" + _SECRET_NAME + r"[\"'])", re.I)
_META_SECRET = re.compile(r"(<meta\b[^>]*?\bname=[\"']" + _SECRET_NAME + r"[\"'][^>]*?\bcontent=[\"'])[^\"']*([\"'])", re.I)
_GREETING = re.compile(r"(>\s*)(Hello|Hi|Hallo|Hola|Bonjour|Ciao|Hej),\s*[^<>{}\n]{1,40}?(\s*<)", re.I)
_LOCATION_LINE = re.compile(r"(id=[\"'](?:glow-ingress-line2|glow-ingress-line1|nav-global-location-slot|contextualIngressPtLabel_deliveryShortLine)[\"'][^>]*>)(.*?)(</)", re.I | re.S)


def scrub_personal(html: str) -> str:
    """The same page without the shopper's name, delivery location, session tokens and e-mail addresses. Returns the input unchanged when it is empty."""
    if not html:
        return html
    out = _INPUT_NAME_FIRST.sub(r"\1[removed]\2", html)
    out = _INPUT_VALUE_FIRST.sub(r"\1[removed]\2", out)
    out = _META_SECRET.sub(r"\1[removed]\2", out)
    out = _GREETING.sub(r"\1\2, [name removed]\3", out)
    out = _LOCATION_LINE.sub(lambda m: m.group(1) + "[location removed]" + m.group(3), out)
    return _EMAIL.sub("[email removed]", out)
