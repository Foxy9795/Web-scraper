"""Recognize product purchase panels that do not state a current single-item offer."""
import json

from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, parse_numeric_price
from app.scraper.page_type import has_priced_product_jsonld
from app.scraper.stock_signals import page_says_unavailable


def _asus_model_overview(html: str) -> bool:
    """The model navigation gives a starting price. The model schema has no offer URL."""
    if "StartingAtWording" not in html and "__startingAtText" not in html:
        return False
    soup = BeautifulSoup(html, "lxml")
    models = set()
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            product = json.loads(tag.string or "")
        except ValueError:
            continue
        if isinstance(product, dict) and product.get("@type") == "Product":
            offer = product.get("offers")
            if isinstance(offer, dict) and offer.get("url") == "" and isinstance(product.get("name"), str):
                models.add(product["name"])
    if not models:
        return False
    if any(el.get_text(strip=True).casefold() == "price starting at" for el in soup.select('[class*="__startingAtText"]')):
        return True
    payload = soup.select_one("script#__NUXT_DATA__")
    try:
        values = json.loads(payload.string or "") if payload else []
    except ValueError:
        return False
    if not isinstance(values, list):
        return False
    for row in values:
        if isinstance(row, dict) and all(type(row.get(k)) is int and 0 <= row[k] < len(values)
                                         for k in ("ProductName", "StartingAtWording", "Price")):
            name, label, price = (values[row[k]] for k in ("ProductName", "StartingAtWording", "Price"))
            if isinstance(name, str) and name in models and label == "Price Starting at" and price == "":
                return True
    return False


def inactive_buybox(html: str, domain: str) -> tuple[bool, ScrapedData | None]:
    """Return (handled, result). An unrendered price template has no stock verdict."""
    if domain == "asus.com":
        return _asus_model_overview(html), None
    samsung = domain == "samsung.com" and "pd-buying-price__" in html
    marks = domain == "marksandspencer.com" and "this item is no longer available" in html.lower()
    if not (samsung or marks) or has_priced_product_jsonld(html):
        return False, None
    soup = BeautifulSoup(html, "lxml")
    title = soup.select_one("h1")
    if not title or not title.get_text(strip=True):
        return False, None
    if samsung:
        panels = soup.select(".pd-buying-price")
        if not panels:
            return False, None
        if any(parse_numeric_price(node.get_text(strip=True)) for panel in panels
               for node in panel.select(".pd-buying-price__new-price-inner")):
            return False, None
        # Only the rendered, product-level stock-alert control states availability.
        alerts = [panel for panel in panels if panel.select_one(".pd-buying-price__cta .tg-out-stock")]
        if not any(page_says_unavailable(panel, ["get stock alert", "notify me"]) for panel in alerts):
            pending = any("{{priceAnchor.priceWrapper.info.totalPrice}}" in panel.get_text() for panel in panels)
            return pending, None
    else:
        panels = soup.select('[class*="sticky-grid_stickyTop"]')
        if not any(page_says_unavailable(panel, ["sorry, this item is no longer available"]) for panel in panels):
            return False, None
    return True, ScrapedData(title=title.get_text(" ", strip=True), in_stock=False, availability_detail="out_of_stock")
