"""
Cross-check of the currency label against the storefront platform's own analytics block.

Some Shopify themes print schema.org markup with a hardcoded `priceCurrency: "USD"` while the page shows a price converted for the
visitor's country (e.g. `/en-in/` storefront: price 5500.0, label USD). Shopify's analytics JSON on the same page states the amount
together with the real currency: {"price":{"amount":5500.0,"currencyCode":"INR"}}.
The label is only changed when one of those platform amounts equals the price we extracted, so an unrelated currencyCode on the page
(shipping, cart, related products) can never relabel a price.
"""
import re
from typing import Optional

_AMOUNT_CURRENCY_RE = re.compile(r'"amount"\s*:\s*"?([\d.]+)"?\s*,\s*"currencyCode"\s*:\s*"([A-Z]{3})"')


def platform_currency_for_price(html: str, price: Optional[float]) -> Optional[str]:
    if not html or not price or price <= 0:
        return None
    seen = set()
    for amount, code in _AMOUNT_CURRENCY_RE.findall(html):
        try:
            value = float(amount)
        except ValueError:
            continue
        if abs(value - price) <= max(0.005, price * 0.001):
            seen.add(code)
    return next(iter(seen)) if len(seen) == 1 else None
