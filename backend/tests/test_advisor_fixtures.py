"""Regression baseline on 21 real store pages saved by the advisor probes of 2026-10-13 (tests/fixtures/html/agent_sonnet): what the extractor reads from each, offline.

pytest-regressions keeps the answer per page in tests/test_advisor_fixtures/*.yml; a change in what is read (price, currency) shows up as a diff to review."""
import gzip
from pathlib import Path

import pytest

from app.scraper.cascade import ScraperCascade

FIXTURES = Path(__file__).parent / "fixtures" / "html" / "agent_sonnet"   # gzip: the pages are 22 MB as plain text
PAGES = {
    "abebooks.com.html": "https://www.abebooks.com/first-edition/Jahrbuch-Photographie-Reproductionstechnik-Jahr-1894-Mitwirkung/30412279366/bd",
    "ae.com_aerie.html": "https://www.ae.com/ca/en/p/women/tops/blouses-button-up-shirts/ae-cropped-button-up-shirt/0355_7159_131",
    "barnesandnoble.com.html": "https://www.barnesandnoble.com/w/peck-peck-bonnie-garmus/1149552676?ean=9781668260425",
    "boxlunch.com.html": "https://www.boxlunch.com/product/disney-pixar-toy-story-4-toy-crew-womens-tank-top/12463745.html",
    "burrow.com.html": "https://burrow.com/products/field-leather-8-piece-u-sectional",
    "castorama.fr.html": "https://www.castorama.fr/vase-stella-terre-cuite-37-cm-deroma/3491780133106_CAFR.prd",
    "creative.com.html": "https://us.creative.com/p/speakers/creative-xf1",
    "eprice.it.html": "https://www.eprice.it/XEROX-106R02758-Toner-Originale-Giallo-per-Phaser-6020/d-7398478",
    "hottopic.com.html": "https://www.hottopic.com/product/marvel-captain-marvel-fighter-faster-girls-t-shirt/11853044.html",
    "hydrow.com.html": "https://hydrow.com/products/rowers/hydrow-arc-rower/",
    "indiamart.com.html": "https://www.indiamart.com/proddetail/monarch-sy-blue-best-e-scooter-2852711425197.html",
    "lenovo.com.html": "https://www.lenovo.com/us/en/p/accessories-and-software/cases-and-bags/backpacks/gx41t08941",
    "lenovo.com_in.html": "https://www.lenovo.com/in/en/p/laptops/legion-laptops/legion-pro-series/legion-pro-7i-gen-10-16-inch-intel/83f500q4in",
    "logitech.com.html": "https://www.logitech.com/en-us/shop/p/ergo-m575s-wireless-trackball",
    "logitechg.com.html": "https://www.logitechg.com/en-us/shop/p/g502-hero-gaming-mouse",
    "marksandspencer.com.html": "https://www.marksandspencer.com/the-beauty-advent-calender-2026/p/hbp61228694",
    "nuphy.com.html": "https://nuphy.com/products/beat-boy",
    "onepeloton.com.html": "https://www.onepeloton.com/shop/bike",
    "purple.com.html": "https://purple.com/pillows/harmony",
    "wickes.co.uk.html": "https://www.wickes.co.uk/Primaflow-White-Radiator-Valve-with-Integrated-Drain-Off-Valve---15mm/p/421549",
    "zivame.com.html": "https://www.zivame.com/zivame-double-layered-underwired-bra-blue.html",
}


@pytest.mark.parametrize("name", sorted(PAGES))
def test_what_the_extractor_reads_from_a_saved_store_page(name, data_regression):
    html = gzip.decompress((FIXTURES / (name + ".gz")).read_bytes()).decode("utf-8", errors="replace")
    data, _tag = ScraperCascade().extract_from_rendered_html(html, PAGES[name])
    data_regression.check({"price": None if data is None else data.price, "currency": None if data is None else data.currency})


@pytest.mark.parametrize(("name", "url", "price", "currency"), [
    ("hifiman.com", "https://store.hifiman.com/index.php/he400se.html", 109.0, "USD"),
    ("microsoft.com", "https://www.microsoft.com/en-in/p/xbox-gift-card-digital-code/cfq7ttc0k7qk", 1699.0, "INR"),
    ("ouraring.com", "https://ouraring.com/store/accessories/oura-ring-4-charger", 59.0, "USD"),
    ("world.taobao.com", "https://world.taobao.com/item/aFZTZmZrelFqdTJBcithWG5PY201UT09.htm", 7818.0, "CNY"),
])
def test_store_price_matches_the_documented_offer(name, url, price, currency):
    # Microsoft uses the checked denomination in the capture. The other prices come from the saved-page review.
    html = gzip.decompress((FIXTURES / f"{name}.html.gz").read_bytes()).decode("utf-8", errors="replace")
    data, _ = ScraperCascade().extract_from_rendered_html(html, url)
    assert data is not None
    assert (data.price, data.currency) == (price, currency)
