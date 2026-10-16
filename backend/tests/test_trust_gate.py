"""Regression tests for the "no fabricated / wrong prices" work (scraper/trust.py and the paths it guards)."""
import json
import re
from pathlib import Path

import pytest

from app.scraper.base_parser import ScrapedData
from app.scraper.cascade import ScraperCascade
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.trust import (
    OFFICIAL_API, PAGE_DOM, PAGE_STRUCTURED, SEARCH_CARD, SEARCH_SNIPPET, THIRD_PARTY_READER,
    currency_for_domain, is_generic_title, slug_matches_title, validate_scraped,
)

APP = Path(__file__).resolve().parents[1] / "app"


def _sd(**kw):
    base = dict(title="Sony WH-1000XM5 Wireless Headphones", price=299.99, currency="USD", price_source=PAGE_DOM)
    base.update(kw)
    return ScrapedData(**base)


# ── titles ────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("title,domain", [
    ("Homepage", "thriftbooks.com"), ("Sale", "x.com"), ("MANGO", "mango.com"), ("Verified Product", "x.com"),
    ("Tracked Product", "x.com"), ("Shop and Save at JCPenney", "jcpenney.com"), ("Namshi Online Shopping", "namshi.com"),
    ("Just a moment...", "x.com"), ("ab", "x.com"), ("sony wh 1000xm5 wireless search results", "bestbuy.com"),
])
def test_page_titles_are_not_products(title, domain):
    assert is_generic_title(title, domain)


def test_real_product_titles_pass():
    assert not is_generic_title("Sony WH-1000XM5 Wireless Noise Cancelling Headphones", "bestbuy.com")
    assert not is_generic_title("MANGO Linen Shirt - Navy", "mango.com")


# ── the gate ──────────────────────────────────────────────────────────────────────────────────────
def test_snippet_prices_are_never_accepted():
    clean, v = validate_scraped(_sd(price_source=SEARCH_SNIPPET), "https://x.com/p/sony-wh-1000xm5", "x.com")
    assert clean is None and "snippet" in v.reason


def test_placeholder_prices_need_structured_evidence():
    url = "https://www.mango.com/us/p/linen-shirt"
    assert validate_scraped(_sd(title="Linen Shirt Navy", price=1.0), url, "mango.com")[0] is None
    assert validate_scraped(_sd(title="Linen Shirt Navy", price=1.0, price_source=PAGE_STRUCTURED), url, "mango.com")[0] is not None


def test_implausible_prices_rejected():
    assert validate_scraped(_sd(price=99900.0), "https://onepeloton.com/p/x", "onepeloton.com")[0] is None
    assert validate_scraped(_sd(price=0.0), "https://x.com/p/y", "x.com")[0] is None
    assert validate_scraped(_sd(price=0.2), "https://x.com/p/y", "x.com")[0] is None
    # INR has a far higher ceiling than USD
    assert validate_scraped(_sd(price=99900.0, currency="INR"), "https://x.in/p/y", "x.in")[0] is not None


def test_implausible_mrp_is_dropped_not_swapped():
    clean, _ = validate_scraped(_sd(price=69.99, original_price=6999.0), "https://x.com/p/y", "x.com")
    assert clean.price == 69.99 and clean.original_price is None
    clean, _ = validate_scraped(_sd(price=100.0, original_price=60.0), "https://x.com/p/y", "x.com")
    assert clean.price == 100.0 and clean.original_price is None
    clean, _ = validate_scraped(_sd(price=80.0, original_price=100.0), "https://x.com/p/y", "x.com")
    assert clean.original_price == 100.0


def test_search_card_must_be_the_same_product():
    url = "https://www.target.com/p/apple-watch-series-9-gps-45mm/-/A-1"
    wrong = _sd(title="Instant Pot Duo 7-in-1 Pressure Cooker", price_source=SEARCH_CARD)
    right = _sd(title="Apple Watch Series 9 GPS 45mm Smartwatch", price_source=SEARCH_CARD)
    assert validate_scraped(wrong, url, "target.com")[0] is None
    assert validate_scraped(right, url, "target.com")[0] is not None
    # no usable slug: only an id-verified card is acceptable
    asin_url = "https://www.amazon.com/dp/B0C8PSMPTH"
    assert validate_scraped(_sd(price_source=SEARCH_CARD), asin_url, "amazon.com")[0] is None
    assert validate_scraped(_sd(price_source=SEARCH_CARD, identity_verified=True), asin_url, "amazon.com")[0] is not None


def test_third_party_reader_needs_title_match():
    url = "https://www.newegg.com/amd-ryzen-7-7800x3d/p/N82E16819113793"
    assert validate_scraped(_sd(title="Corsair Vengeance DDR5 32GB", price_source=THIRD_PARTY_READER), url, "newegg.com")[0] is None
    assert validate_scraped(_sd(title="AMD Ryzen 7 7800X3D Desktop Processor", price_source=THIRD_PARTY_READER), url, "newegg.com")[0] is not None


def test_country_domain_overrides_silent_usd_default():
    clean, _ = validate_scraped(_sd(price=4999.0, currency="USD"), "https://www.metroshoes.in/p/shoe", "metroshoes.in")
    assert clean.currency == "INR"
    # a currency the page itself states (structured data) is trusted
    clean, _ = validate_scraped(_sd(price=49.0, currency="USD", price_source=PAGE_STRUCTURED), "https://shop.co.uk/p/x", "shop.co.uk")
    assert clean.currency == "USD"
    # a non-USD currency contradicting the storefront from an untrusted source is rejected
    assert validate_scraped(_sd(currency="INR"), "https://shop.co.uk/p/x", "shop.co.uk")[0] is None
    assert currency_for_domain("amazon.co.uk") == "GBP" and currency_for_domain("amazon.com") is None


def test_slug_matching_helper():
    assert slug_matches_title("https://x.com/p/sony-wh-1000xm5-headphones", "Sony WH-1000XM5 Headphones") is True
    assert slug_matches_title("https://x.com/p/sony-wh-1000xm5-headphones", "Instant Pot Cooker") is False
    assert slug_matches_title("https://x.com/dp/B0C8PSMPTH", "Anything") is None


# ── cascade integration ───────────────────────────────────────────────────────────────────────────
def _page(name, price, extra=""):
    return f"""<html><head><script type="application/ld+json">
    {json.dumps({"@context": "https://schema.org", "@type": "Product", "name": name,
                 "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD", "availability": "https://schema.org/InStock"}})}
    </script>{extra}</head><body><h1>{name}</h1></body></html>"""


def test_homepage_with_placeholder_price_is_rejected_by_cascade():
    from app.scraper.stores import get_parser_for_url
    c = ScraperCascade()
    url = "https://www.mango.com/"
    data, _ = c._extract_product_from_html(_page("MANGO", 1.0), url, "mango.com", get_parser_for_url(url), "L1_HTTPX")
    assert data is None


def test_real_product_page_still_accepted_by_cascade():
    from app.scraper.stores import get_parser_for_url
    c = ScraperCascade()
    url = "https://www.example-shop.com/p/linen-shirt"
    data, _ = c._extract_product_from_html(_page("Linen Shirt Navy", 49.0), url, "example-shop.com", get_parser_for_url(url), "L1_HTTPX")
    assert data and data.price == 49.0 and data.price_source == PAGE_STRUCTURED


# ── hard-coded Newegg result is gone ──────────────────────────────────────────────────────────────
def test_no_hardcoded_newegg_product_left_in_source():
    src = (APP / "scraper" / "enterprise_api_resolvers.py").read_text(encoding="utf-8")
    assert "7800X3D" not in src and "N82E16819113793" not in src and "MERCHANT_SYNC" not in src
    assert not re.search(r"price\s*=\s*389", src)


@pytest.mark.asyncio
async def test_newegg_resolver_returns_nothing_when_page_unreadable(monkeypatch):
    import httpx
    from app.core.config import settings
    from app.scraper.enterprise_api_resolvers import enterprise_api_resolvers

    monkeypatch.setattr(settings, "ALLOW_THIRD_PARTY_READERS", True)

    class Boom:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): raise httpx.ConnectError("blocked")

    monkeypatch.setattr(httpx, "AsyncClient", Boom)
    got = await enterprise_api_resolvers.resolve_newegg("https://www.newegg.com/amd-ryzen-7-7800x3d/p/N82E16819113793")
    assert got is None


@pytest.mark.asyncio
async def test_amazon_search_never_returns_a_different_asin(monkeypatch):
    """Previously the first search card won when the ASIN was absent, and its URL replaced the tracked one."""
    import curl_cffi.requests as cc

    html = """<html><body>
      <div data-component-type="s-search-result" data-asin="B0AAAAAAAA"><h2><a><span>Totally Different Gadget</span></a></h2>
      <span class="a-price"><span class="a-offscreen">$12.99</span></span></div></body></html>"""

    class Resp:
        status_code = 200
        text = html

    class Sess:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return Resp()

    monkeypatch.setattr(cc, "AsyncSession", Sess)
    got = await ScraperCascade()._resolve_amazon_via_search("https://www.amazon.com/dp/B0C8PSMPTH", "amazon.com")
    assert got is None


@pytest.mark.asyncio
async def test_amazon_card_without_a_price_block_never_takes_a_price_from_its_text(monkeypatch):
    """amazon.de, ASIN B0DBJ5PBLT: the card of an unavailable item had no price block but its text said "More buying choices ... EUR 59,98"
    (other sellers). The text fallback read that as the product's price and labelled it ID_VERIFIED; the page itself shows no buy-box price."""
    import curl_cffi.requests as cc

    html = """<html><body>
      <div data-component-type="s-search-result" data-asin="B0DBJ5PBLT"><h2><a><span>Logitech G Astro A50 Lightspeed Kabelloses Gaming-Headset</span></a></h2>
      <div>Weitere Kaufoptionen ab EUR 59,98 (3 gebrauchte und neue Angebote)</div></div></body></html>"""

    class Resp:
        status_code = 200
        text = html

    class Sess:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return Resp()

    monkeypatch.setattr(cc, "AsyncSession", Sess)

    async def no_dp(self, url, proxy):          # the product page has no buy-box price either
        return "<html><body><span id='productTitle'>Astro A50</span></body></html>", 200
    monkeypatch.setattr(ScraperCascade, "_layer_2_curl_cffi", no_dp)
    got = await ScraperCascade()._resolve_amazon_via_search("https://www.amazon.de/dp/B0DBJ5PBLT", "amazon.de")
    assert got is None or not got.price


@pytest.mark.asyncio
async def test_amazon_direct_page_without_a_buy_box_never_takes_a_sponsored_or_carousel_price(monkeypatch):
    """amazon.de B0DBJ5PBLT ("cannot be shipped to your location"): no buy-box price, but a sponsored ad and a "value pick" widget carried other
    products' prices. A page-wide `span.a-price` selector read one of them and the result was labelled ID_VERIFIED. Now: no price, stock unavailable."""
    from app.scraper import enterprise_api_resolvers as mod

    html = """<html><body><span id="productTitle">Logitech G Astro A50 Lightspeed Gaming Headset</span>
      <div id="availability"><span>Dieser Artikel kann nicht an den von dir ausgewählten Zustellungsort versendet werden.</span></div>
      <div id="sp_detail"><span class="a-price"><span class="a-offscreen">EUR 59,98</span></span></div>
      <div id="value-pick"><span class="a-price"><span class="a-offscreen">EUR 189,00</span></span></div>
      <div id="sims-consolidated-1_feature_div"><span class="a-price"><span class="a-offscreen">EUR 12,34</span></span></div></body></html>"""

    class Resp:
        status_code = 200
        text = html

    class Sess:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    async def fake_get(*a, **k):
        return Resp()

    monkeypatch.setattr(mod, "AsyncSession", Sess)
    monkeypatch.setattr(mod, "get_with_retry", fake_get)
    got = await mod.enterprise_api_resolvers.resolve_amazon("https://www.amazon.de/dp/B0DBJ5PBLT", "amazon.de")
    assert got is not None and not got.price
    assert got.in_stock is False


# ── JSON-LD: main product wins, highPrice is not an MRP, used offers ignored ───────────────────────
def test_jsonld_prefers_main_product_over_related_items():
    main = {"@type": "Product", "name": "Sony WH-1000XM5 Headphones", "sku": "XM5",
            "offers": {"@type": "Offer", "price": "349.99", "priceCurrency": "USD"},
            "isSimilarTo": {"@type": "Product", "name": "Cheap Earbuds", "offers": {"@type": "Offer", "price": "9.99", "priceCurrency": "USD"}}}
    carousel = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "item": {"@type": "Product", "name": "Phone Case", "offers": {"@type": "Offer", "price": "4.99", "priceCurrency": "USD"}}}]}
    html = "".join(f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in (carousel, main))
    got = extract_schema_jsonld(f"<html><head>{html}</head></html>", "https://shop.com/p/sony-wh-1000xm5")
    assert got.title.startswith("Sony") and got.price == 349.99


def test_jsonld_highprice_is_not_a_list_price():
    node = {"@type": "Product", "name": "Gaming Laptop", "offers": {"@type": "AggregateOffer", "lowPrice": "999", "highPrice": "1899", "priceCurrency": "USD"}}
    got = extract_schema_jsonld(f'<html><head><script type="application/ld+json">{json.dumps(node)}</script></head></html>', "https://shop.com/p/laptop")
    assert got.price == 999.0 and got.original_price in (None, 999.0)


def test_jsonld_used_offer_does_not_set_the_price():
    node = {"@type": "Product", "name": "Mirrorless Camera", "offers": [
        {"@type": "Offer", "price": "799", "priceCurrency": "USD", "itemCondition": "https://schema.org/NewCondition"},
        {"@type": "Offer", "price": "299", "priceCurrency": "USD", "itemCondition": "https://schema.org/UsedCondition"}]}
    got = extract_schema_jsonld(f'<html><head><script type="application/ld+json">{json.dumps(node)}</script></head></html>', "https://shop.com/p/camera")
    assert got.price == 799.0


# ── currency ──────────────────────────────────────────────────────────────────────────────────────
def test_regional_amazon_parser_carries_requested_domain():
    from app.scraper.stores import get_parser_for_url
    assert get_parser_for_url("https://www.amazon.co.uk/dp/B000000000").domain == "amazon.co.uk"
    assert get_parser_for_url("https://www.amazon.de/dp/B000000000").domain == "amazon.de"


def test_currency_text_codes_are_whole_words():
    from app.services.currency import infer_currency_from_domain_or_text as f
    assert f("shop.com", "Best Runners. sale") == "USD"
    assert f("shop.com", "Neuro gear") == "USD"
    assert f("shop.com", "Rs. 499") == "INR"
    assert f("shop.com", "EUR 20") == "EUR"


def test_mrp_pair_never_swaps_prices():
    assert UniversalPriceSanitizer.validate_price_mrp_pair(449.0, 369.99) == (449.0, 449.0)


def test_fabricating_ingest_scripts_are_gone():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("ingest_all_850_stores.py", "master_ingest_all_850_stores.py", "batch_ingest_remaining.py", "second_pass_discovery.py"):
        assert not (scripts / name).exists()
    for p in scripts.glob("*.py"):
        assert "rating=4.5" not in p.read_text(encoding="utf-8", errors="ignore"), p.name


# ── homepages and page-declared currency ─────────────────────────────────────────────────────────
def test_homepage_urls_are_never_products():
    from app.scraper.trust import is_homepage_url
    assert is_homepage_url("https://www.skechers.com/") and is_homepage_url("https://www.realme.com/in")
    assert is_homepage_url("https://shop.com/en-gb/")
    assert not is_homepage_url("https://shop.com/tv") and not is_homepage_url("https://shop.com/p/shoe")
    clean, v = validate_scraped(_sd(title="Lifestyle footwear for the whole family", price=225.0), "https://www.skechers.com/", "skechers.com")
    assert clean is None and "homepage" in v.reason


def test_page_declared_currency_beats_the_guess():
    from app.scraper.trust import detect_page_currency
    assert detect_page_currency('<script>Shopify.currency = {"active":"INR","rate":"1.0"};</script>') == "INR"
    assert detect_page_currency('<meta property="og:price:currency" content="gbp">') == "GBP"
    assert detect_page_currency('<span itemprop="priceCurrency" content="EUR">') == "EUR"
    assert detect_page_currency("<html>no currency here</html>") is None


def test_capacity_mismatch_is_a_different_product():
    url = "https://www.flipkart.com/apple-iphone-15-black-128-gb/p/itm6ac6485515a"
    assert slug_matches_title(url, "Apple iPhone 15 (Black, 256 GB)") is False
    assert slug_matches_title(url, "Apple iPhone 15 (Black, 128 GB)") is True
    assert is_generic_title("Sennheiser Official Online Store", "sennheiser-hearing.com")


def test_search_card_sharing_only_generic_words_is_refused():
    from app.scraper.trust import search_card_mismatch
    url = "https://www.flipkart.com/solaceactive-solid-men-round-neck-reversible-maroon-t-shirt/p/itm007f14f7e973f"
    assert search_card_mismatch(url, "Soulhug Solid Men Round Neck Black T-Shirt")
    assert search_card_mismatch(url, "SolaceActive Solid Men Round Neck Reversible Maroon T-Shirt") is None
    url2 = "https://www.flipkart.com/rockyard-back-cover-oneplus-6t-a6010/p/itm007f3fa8e9b7f"
    assert search_card_mismatch(url2, "Forego Back Cover for OnePlus Nord CE 3 Lite 5G")


def test_store_name_with_ampersand_is_a_generic_title():
    from app.scraper.trust import is_generic_title
    assert is_generic_title("Barnes & Noble", "barnesandnoble.com")
    assert not is_generic_title("The Housemaid by Freida McFadden | Barnes & Noble", "barnesandnoble.com")


def test_product_details_is_a_page_title():
    from app.scraper.trust import is_generic_title
    assert is_generic_title("Product Details", "bws.com.au")


@pytest.mark.parametrize("url", [
    "https://www.nflshop.com/las-vegas-raiders/fanatics-men/t-36820470+br-621144+ga-12+z-991-3570635625",
    "https://www.fanatics.com/collectibles-and-memorabilia/d-31559959+z-9268241-3885281878",
    "https://store.nba.com/sale-items/os-45+z-9064111530-3583362719",
    "https://www.lego.com/en-gb/themes/creator-3-in-1",
    "https://www.abercrombie.com/shop/wd/mens-tops-new-arrivals",
    "https://www.hsn.com/shop/customer-picks/1845",
    "https://www.esteelauder.com/products/35806/product-catalog/fragrance/candles",
])
def test_team_theme_and_department_pages_are_listings(url):
    from app.scraper.trust import is_listing_url
    assert is_listing_url(url)


@pytest.mark.parametrize("url", [
    "https://www.fanatics.com/nfl/dallas-cowboys/dallas-cowboys-nike-home-game-jersey/o-83141462+t-26341837+p-6091104718+z-9-4195640320",
    "https://www.macys.com/shop/product/philipp-plein-valentine-charm-friendship-bracelet?ID=20078828",
    "https://www.bloomingdales.com/shop/product/michael-aram-white-orchid-vanity-tray?ID=1775841",
    "https://www.lego.com/en-gb/product/millennium-falcon-75375",
])
def test_product_pages_under_the_same_prefixes_are_not_listings(url):
    from app.scraper.trust import is_listing_url
    assert not is_listing_url(url)


@pytest.mark.parametrize("url", [
    "https://www.hollisterco.com/shop/wd/p/boxy-textural-crew-sweater-63938321?categoryId=12556&faceout=model&seq=01",
    "https://www.abercrombie.com/shop/wd/p/high-rise-90s-straight-jean-56421130",
    "https://themeisle.com/themes/neve/",
    "https://www.coleparmer.com/product-catalog/masterflex-pump-head-77200",
    "https://www.crateandbarrel.com/marin-collection",
    "https://www.lenox.com/butterfly-meadow-collection",
])
def test_real_product_pages_are_not_swept_up_by_the_listing_families(url):
    from app.scraper.trust import is_listing_url
    assert not is_listing_url(url)
