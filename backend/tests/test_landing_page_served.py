"""A product URL answered with the store's own landing page: none of its prices belong to the requested product.

Recorded pages (tests/fixtures/html/page_type/, real markup trimmed to what the check reads):
  * store.nintendo.com /us/store/products/<slug>-<id>/ came back as the "Nintendo Store" home (canonical /us/store/); the first tile, "DOOM + DOOM II
    $9.99", used to be stored as the price of the Pokemon Pokopia Expansion Pass.
  * spaces.in /products/<slug> came back as the SPACES home page (canonical https://spaces.in/).
  * amazon.sg / sndb.in are the guards: Amazon's canonical names the parent ASIN (a sibling, not a parent path) and WordPress's canonical is
    "/?product=<slug>", so both are product pages and must keep working.
"""
from pathlib import Path

import pytest

from app.scraper import page_type
from app.scraper.cascade import ScraperCascade
from app.scraper.fetch_policy import redirect_is_suspicious
from app.scraper.page_type import served_landing_page_for_product_url as served_landing
from app.scraper.trust import registrable_site

FIXTURES = Path(__file__).parent / "fixtures" / "html" / "page_type"
NINTENDO_URL = "https://store.nintendo.com/us/store/products/pokemon-pokopia-expansion-pass-70070000037146-switch-2/"
SPACES_URL = "https://spaces.in/products/zera-hygro-cotton-233-tc-percale-weave-geometric-design-large-bedsheet-with-2-pillow-covers-light-grey"
AMAZON_SG_URL = "https://amazon.sg/JEMITOP-Stretch-Wrinkle-Shirts-Wedding/dp/B0CQX35826/ref=is_sr_dp_3?dib=abc&keywords=shirt&qid=1791130550&sr=8-1"
SNDB_URL = "https://sndb.in/product/potassium-bicarbonate/"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _page(canonical: str, title: str = "Home", body: str = "", extra_head: str = "") -> str:
    return f'<html><head><title>{title}</title><link rel="canonical" href="{canonical}">{extra_head}</head><body>{body}</body></html>'


# ── the recorded store-home pages ────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_nintendo_home_served_for_a_product_url_is_not_that_product():
    html = _fixture("nintendo_store_home_served_for_product_url.html")
    assert "$9.99" in html and "DOOM + DOOM II" in html          # the tile a DOM scan used to take for the Pokopia Expansion Pass
    assert served_landing(html, NINTENDO_URL)
    data, _ = ScraperCascade().extract_from_rendered_html(html, NINTENDO_URL)
    assert data is None or not data.price


def test_spaces_home_served_for_a_product_url_is_not_that_product():
    assert served_landing(_fixture("spaces_home_served_for_product_url_head.html"), SPACES_URL)


def test_the_same_home_page_is_fine_when_the_home_page_was_what_we_asked_for():
    html = _fixture("nintendo_store_home_served_for_product_url.html")
    assert not served_landing(html, "https://www.nintendo.com/us/store/")


# ── product pages that must keep their price ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_amazon_canonical_naming_the_parent_asin_is_still_the_requested_product():
    html = _fixture("amazon_sg_pdp_canonical_names_parent_asin.html")
    assert not served_landing(html, AMAZON_SG_URL)
    data, _ = ScraperCascade().extract_from_rendered_html(html, AMAZON_SG_URL)
    assert data is not None and data.price == 35.06 and data.currency == "SGD"


def test_wordpress_canonical_that_still_names_the_slug_is_the_same_product():
    assert not served_landing(_fixture("sndb_wordpress_canonical_query_slug_head.html"), SNDB_URL)


@pytest.mark.parametrize("canonical,url", [
    ("https://shop.example.com/products/blue-kettle", "https://shop.example.com/products/blue-kettle"),                      # the page is itself
    ("https://shop.example.com/products/blue-kettle", "https://shop.example.com/collections/kitchen/products/blue-kettle"),  # Shopify collection path
    ("https://shop.example.com/products/blue-kettle", "https://shop.example.com/products/blue-kettle/987654"),               # shortened product canonical
    ("https://shop.example.com/products/blue-kettle", "https://shop.example.com/products/blue-kettle?variant=2"),            # variant query
    ("https://shop.example.com/?product=blue-kettle", "https://shop.example.com/product/blue-kettle/"),                         # WordPress: the query still names the slug
    ("https://other-site.example.org/us/store/", "https://shop.example.com/us/store/products/blue-kettle-123456/"),         # another site's page
    ("https://shop.example.com/us/store/products/blue-kettle-123456/", "https://shop.example.com/us/store/products/blue-kettle-123456/ref=x"),
])
def test_canonicals_that_are_not_a_parent_landing_page_never_fire(canonical, url):
    assert not served_landing(_page(canonical, title="Something else entirely"), url)


def test_a_canonical_parent_alone_is_not_enough_when_the_title_names_the_product():
    html = _page("https://shop.example.com/us/store/", title="Blue Kettle 1.7L | Example Shop")
    assert not served_landing(html, "https://shop.example.com/us/store/products/blue-kettle-123456/")


def test_a_canonical_parent_with_an_unrelated_title_fires_and_a_relative_canonical_is_resolved():
    url = "https://shop.example.com/us/store/products/blue-kettle-123456/"
    assert served_landing(_page("https://shop.example.com/us/store/", title="Example Shop"), url)
    assert served_landing(_page("/us/store/", title="Example Shop"), url)


def test_product_markup_beats_the_canonical_rule():
    ld = '<script type="application/ld+json">{"@type":"Product","name":"Blue Kettle","offers":{"price":"20"}}</script>'
    html = _page("https://shop.example.com/us/store/", title="Example Shop", extra_head=ld)
    assert not served_landing(html, "https://shop.example.com/us/store/products/blue-kettle-123456/")


def test_a_slug_with_no_words_cannot_be_compared_with_the_title_so_it_does_not_fire():
    assert not served_landing(_page("https://shop.example.com/store/", title="Example Shop"), "https://shop.example.com/store/p/123456")


def test_no_canonical_no_html_no_url_never_fire():
    assert not served_landing("<html><head><title>Home</title></head></html>", NINTENDO_URL)
    assert not served_landing("", NINTENDO_URL)
    assert not served_landing(_page("https://shop.example.com/"), "")


# ── helper moved out of fetch_policy ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_registrable_site_groups_subdomains_and_keeps_two_part_country_suffixes():
    assert registrable_site("store.nintendo.com") == registrable_site("www.nintendo.com") == "nintendo.com"
    assert registrable_site("www.jdsports.co.uk") == "jdsports.co.uk"
    assert registrable_site("shop.example.com:8443") == "example.com"


def test_redirect_to_the_store_home_is_still_suspicious():
    assert redirect_is_suspicious("https://www.example.com/products/blue-kettle-1", "https://www.example.com/")
    assert redirect_is_suspicious("https://www.example.com/p/1", "https://other-site.net/somewhere")
    assert not redirect_is_suspicious("https://example.com/p/1", "https://www.example.com/p/1")


def test_landing_page_check_is_exposed_next_to_the_other_page_type_gates():
    assert callable(page_type.served_landing_page_for_product_url)
