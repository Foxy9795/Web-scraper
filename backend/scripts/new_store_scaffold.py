"""Creates the three files a new store scraper needs, from templates:

    python scripts/new_store_scaffold.py example.in "Example India" --currency INR

  backend/app/scraper/stores/extra/<slug>.py        the parser (selector table style; edit the selectors after looking at the SAVED page)
  backend/tests/store_fixtures/<domain>/README.md   where the saved product pages go (rendered HTML, 2-3 products incl. one on sale and one out of stock)
  backend/tests/stores/test_<slug>.py               a test that reads every saved page and checks price / currency / title / stock

Nothing here contacts a store. Save pages with the PriceHound extension or from the pages the app already keeps (backend/data_app/extension_pages, products/*/stores/*/pages).
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PARSER = '''"""{name} ({domain}). Written from the saved pages in tests/store_fixtures/{domain}/ . Selectors are the ones the page itself uses for the buy box."""
from typing import Optional

from bs4 import BeautifulSoup

from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.stores.selector_table import SelectorTableParser

DOMAINS = ("{domain}",)


class Parser(SelectorTableParser):
    """Price from the CSS selector below (after JSON-LD / embedded state, which the shared pipeline tries first). Add `original_selector` for a struck-through list price."""
    price_selector = "span.price"           # EDIT: the buy box's price, as seen in a saved page
    original_selector: Optional[str] = None
    currency: Optional[str] = "{currency}"

    # Override `_parse_css_fallback` only when the page needs more than a selector (stock, variants, a price in an inline JSON blob). Never return a value the page does not state.
'''

TEST = '''"""{name}: every saved page in tests/store_fixtures/{domain}/ must give the price, currency and title written in its sidecar `<page>.expected.json`:
{{"title_contains": "...", "price": 1234.5, "currency": "{currency}", "in_stock": true}}  (in_stock may be null when the page does not say)."""
import json
from pathlib import Path

import pytest

from app.scraper.cascade import ScraperCascade

FIXTURES = Path(__file__).resolve().parents[1] / "store_fixtures" / "{domain}"
PAGES = sorted(FIXTURES.glob("*.html")) if FIXTURES.exists() else []


@pytest.mark.skipif(not PAGES, reason="no saved pages for {domain} yet")
@pytest.mark.parametrize("page", PAGES, ids=[p.name for p in PAGES])
def test_saved_page_is_read_correctly(page):
    expected = json.loads(page.with_suffix(".expected.json").read_text(encoding="utf-8"))
    html = page.read_text(encoding="utf-8", errors="ignore")
    url = expected.get("url") or "https://www.{domain}/"
    data, _tag = ScraperCascade().extract_from_rendered_html(html, url)
    assert data is not None, "nothing was read from the saved page"
    assert expected["title_contains"].lower() in (data.title or "").lower()
    assert data.price == pytest.approx(expected["price"])
    assert data.currency == expected["currency"]
    if expected.get("in_stock") is not None:
        assert data.in_stock_known and data.in_stock is expected["in_stock"]
'''

README = """# Saved pages for {domain}

Put 2-3 rendered product pages here as `<something>.html`, each with `<something>.expected.json`:

    {{"url": "https://www.{domain}/p/...", "title_contains": "Product name words", "price": 1234.5, "currency": "{currency}", "in_stock": true}}

Include one page that is on sale (list price shown) and one that is out of stock. Save pages from a real browser (the extension keeps them in backend/data_app/extension_pages) so
they are what a person sees. The values in `.expected.json` are copied from what the PAGE shows, never from the parser's output.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("name", nargs="?", default=None)
    ap.add_argument("--currency", default="USD")
    a = ap.parse_args()
    domain = a.domain.lower().removeprefix("www.")
    name = a.name or domain
    slug = re.sub(r"[^a-z0-9]+", "_", domain)
    files = {
        ROOT / "app" / "scraper" / "stores" / "extra" / f"{slug}.py": PARSER.format(name=name, domain=domain, currency=a.currency),
        ROOT / "tests" / "store_fixtures" / domain / "README.md": README.format(domain=domain, currency=a.currency),
        ROOT / "tests" / "stores" / f"test_{slug}.py": TEST.format(name=name, domain=domain, currency=a.currency),
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            print("kept (exists):", path)
            continue
        path.write_text(text, encoding="utf-8")
        print("created:", path)


if __name__ == "__main__":
    main()
