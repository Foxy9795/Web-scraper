"""IKEA UK's branch-specific Re-shop and Re-use offer details."""
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.stock_signals import visible_text_contains
from app.scraper.trust import PAGE_DOM


def read_offer(html: str, url: str, layer: str) -> ScrapedData | None:
    requested = urlsplit(url)
    soup = BeautifulSoup(html, "lxml")
    panels = soup.select('article[aria-label="Product details"]')
    if len(panels) != 1 or panels[0].get("aria-busy") == "true":
        return None
    panel = panels[0]
    # A stale single-page-app view can contain the previous offer. Its own
    # reservation link identifies both the branch and the offer being displayed.
    for link in panel.select("a[href]"):
        target = urlsplit(urljoin(url, link["href"]))
        if target.hostname != requested.hostname:
            continue
        return_to = parse_qs(target.query).get("from", [""])[0]
        offer = urlsplit(return_to or target.geturl())
        if (offer.hostname == requested.hostname and offer.path == requested.path
                and offer.fragment == requested.fragment.rstrip("/") + "/reservation-summary"):
            break
    else:
        return None
    heading = panel.select_one(".price-module h2")
    if not heading:
        return None

    def read_price(selector: str) -> float | None:
        node = panel.select_one(selector + " .price__sr-text")
        if node is None:
            return None
        match = re.fullmatch(r"(?:Previous price\s+)?£\s*([\d,]+(?:\.\d{2})?)", node.get_text(" ", strip=True))
        return UniversalPriceSanitizer.parse_numeric_price(match[1], "GBP") if match else None

    current = read_price(".price-module__current-price")
    if not current:
        return None
    data = ScrapedData(
        title=heading.get_text(" ", strip=True), price=current, currency="GBP",
        original_price=read_price(".price-module__comparison-price"), identity_verified=True,
        price_source=PAGE_DOM, winning_selector="css:.price-module__current-price .price__sr-text",
        resolution_layer=layer, url=url, sku=requested.fragment.rstrip("/").rsplit("/", 1)[-1],
    )
    for row in panel.select("li"):
        label = row.select_one(".list-view-item__title")
        if not label:
            continue
        wording = label.get_text(" ", strip=True)
        if not visible_text_contains(label, [wording]):
            continue
        description = row.select_one(".list-view-item__description")
        if wording == "Product Condition" and description:
            data.condition_grade = description.get_text(" ", strip=True).lower()
        location = re.fullmatch(r"Available in (IKEA .+)", wording)
        if location:
            data.in_stock = True
            data.availability_detail = "available_for_pickup"
            data.location_used = location[1]
    return data
