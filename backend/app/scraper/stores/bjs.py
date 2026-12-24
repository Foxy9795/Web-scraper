"""
BJ's Wholesale Club (bjs.com): the product page carries its own item record in the embedded page state (the live price API call is behind an Akamai
challenge, so a rendered page often shows only a price skeleton, but the state blob is already in the HTML).

The record read here: description {itemId, name, available} + itemPrices[itemId] {offerPrice, priceStrike} for the SAME itemId. Identity: the record's name,
slugified, must be the URL's slug (the URL carries the family id, the record the club item id, so the ids differ by design).
MAP ("mapPrice") is a manufacturer-advertised minimum shown only in the cart; it is never the price.
"""
import re
from typing import Optional
from urllib.parse import urlparse

from app.scraper.base_parser import BaseStoreParser, ScrapedData


def _slug(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (text or "").lower().replace(".", ""))).strip("-")


class BjsParser(BaseStoreParser):
    def __init__(self, domain: str = "bjs.com"):
        super().__init__(domain=domain)

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        # identity-checked read only: the generic 'first offerPrice on the page' regex would take a related product's price, so it is not run here
        parsed_path = urlparse(getattr(self, "_url", "") or "").path or ""
        m_slug = re.search(r"/product/([a-z0-9-]+)/\d{10,}", parsed_path, re.I)
        m_id = re.search(r"/product/[a-z0-9-]+/(\d{10,})", parsed_path, re.I)
        slug = m_slug.group(1).lower() if m_slug else ""
        target_id = m_id.group(1) if m_id else ""
        for rec in re.finditer(r'"description":\{"itemId":"(\d{10,})","available":(\d)[^{}]*?"name":"([^"]{3,200})"', html):
            item_id, available, name = rec.group(1), rec.group(2), rec.group(3)
            name_slug = _slug(name)
            is_match = (target_id and target_id == item_id) or (slug and (slug == name_slug or slug in name_slug or name_slug in slug))
            if not is_match and (slug or target_id):
                continue
            price = re.search(r'"itemPrices":\{"%s":\{[^{}]*?"offerPrice":([\d.]+)' % item_id, html)
            strike = re.search(r'"itemPrices":\{"%s":\{[^{}]*?"priceStrike":([\d.]+)' % item_id, html)
            if not price or float(price.group(1)) <= 0:
                continue
            data.title = data.title or name
            data.price = float(price.group(1))
            data.currency = "USD"
            data.price_source = "PAGE_STRUCTURED"
            data.winning_selector = f"bjs.com:itemPrices[{item_id}]"
            if strike and float(strike.group(1)) > data.price:
                data.original_price = float(strike.group(1))
            if available == "0":
                data.in_stock = False
            return
        data.price_source = None   # no record for this URL's product: the page's other prices are not ours

    def parse(self, html: str, url: str = "") -> Optional[ScrapedData]:
        self._url = url
        return super().parse(html, url)
