"""Exact ASUS India eStore offers on the manufacturer's single-model retailer pages."""
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.services.currency import explicit_currency


def estore_offer(soup: BeautifulSoup, data: ScrapedData | None = None) -> ScrapedData | None:
    canonical = soup.select_one('link[rel="canonical"][href]')
    if not canonical:
        return None
    page = urlsplit(canonical["href"])
    if page.hostname not in {"www.asus.com", "asus.com"} or not page.path.startswith("/in/") or not page.path.rstrip("/").endswith("/where-to-buy"):
        return None
    title = soup.select_one('h1[class*="__modelName___"]')
    # The table can sell several configurations. Only a page offering one SKU
    # can pair its header price with a particular retailer's inventory.
    if not title or len(soup.select('a[class*="__tdBuyButton___"]')) != 1:
        return None
    panel = soup.select_one('[class*="__ecButtonContainer___"]')
    if not panel:
        return None
    label = panel.select_one('[class*="__startingAtText___"]')
    price_node = panel.select_one('[class*="__price___"]')
    purchase = panel.select_one('a[class*="__buyBTN___"][href]')
    if not label or label.get_text(strip=True).casefold() != "asus estore price" or not price_node or not purchase:
        return None
    target = urlsplit(purchase["href"])
    if target.scheme != "https" or target.hostname != "in.store.asus.com" or not target.path.endswith(".html"):
        return None
    printed = price_node.get_text(" ", strip=True)
    cost = parse_numeric_price(printed)
    currency = explicit_currency(printed)
    if not cost or cost <= 0 or not currency:
        return None
    # A stock badge in a third-party seller's row says nothing about ASUS stock.
    states = set()
    for row in soup.select('[class*="__contentContainer___"]'):
        link = row.select_one("a[href]")
        badge = row.select_one('[class*="__stock___"]')
        if link and badge and link["href"] == purchase["href"]:
            states.add(badge.get_text(" ", strip=True).casefold())
    if states not in ({"in stock"}, {"out of stock"}):
        return None
    data = data or ScrapedData()
    data.title = title.get_text(" ", strip=True)
    data.price = cost
    data.currency = currency
    data.displayed_offer = (cost, currency)
    data.in_stock = states == {"in stock"}
    data.winning_selector = 'css:[class*="__ecButtonContainer___"] [class*="__price___"]'
    return data


class AsusParser(BaseStoreParser):
    def _parse_meta_tags(self, soup: BeautifulSoup, data: ScrapedData):
        super()._parse_meta_tags(soup, data)
        if not data.price:
            estore_offer(soup, data)
