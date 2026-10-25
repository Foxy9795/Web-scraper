"""offline: python scripts/_offline.py file.html URL  -> what extract_from_rendered_html makes of a saved page (no network)"""
import sys, logging
logging.basicConfig(level=logging.INFO)
sys.path.insert(0, ".")
from app.scraper.cascade import ScraperCascade
c = ScraperCascade()
html = open(sys.argv[1], encoding="utf8", errors="replace").read()
d, tag = c.extract_from_rendered_html(html, sys.argv[2])
print(tag, d and (d.price, d.original_price, d.currency, (d.title or "")[:60], d.price_source, d.winning_selector))
