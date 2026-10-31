"""Prints what the shared pipeline reads from a SAVED page (no network): title, price, currency, stock, size prices.

    python scripts/probe_saved_page.py <page.html> [page_url]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.scraper.cascade import ScraperCascade  # noqa: E402

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8", errors="ignore")
url = sys.argv[2] if len(sys.argv) > 2 else (text.split("\n", 1)[0].removeprefix("<!-- source: ").removesuffix(" -->") if text.startswith("<!-- source:") else "https://example.com/")
data, tag = ScraperCascade().extract_from_rendered_html(text, url)
print("url:", url, "| layer:", tag)
if data is None:
    print("nothing read")
else:
    print("title:", data.title, "| price:", data.price, data.currency, "| list price:", data.original_price, "| in stock:", data.in_stock if data.in_stock_known else "unknown",
          "| sizes:", len(getattr(data, "size_prices", {}) or {}))
