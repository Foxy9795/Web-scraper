import asyncio
import time
import pytest
from bs4 import BeautifulSoup

from app.core.config import settings
from app.scraper.cascade import ScraperCascade, note_seen_page
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.parsers.amazon_us import third_party_offer_price
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier
from app.scraper.stores.bjs import BjsParser
from app.scraper.stores.extra.alternate_de import Parser as AlternateDeParser
from app.scraper.vat_resolver import resolve_gross_price
from app.services.image_resolver import _evaluate_host_safety, _fallback_matches_product, is_safe_url_host
from app.services.session_vault import SessionVaultManager


def test_session_vault_user_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    vault = SessionVaultManager()
    vault.save_session("example.com", cookies={"session": "user1-secret"}, headers={"X-User": "1"}, user_id=1)

    assert vault.get_cookies("example.com", user_id=1) == {"session": "user1-secret"}
    assert vault.get_cookies("example.com", user_id=2) == {}
    assert vault.get_headers("example.com", user_id=2) == {}


def test_ssrf_blocks_octal_trailing_dot_and_ipv6_variants():
    assert not is_safe_url_host("http://metadata.google.internal./computeMetadata/v1/")
    assert not _evaluate_host_safety("0177.0.0.1")
    assert not _evaluate_host_safety("0x7f.0.0.1")
    assert not _evaluate_host_safety("::127.0.0.1")
    assert not _evaluate_host_safety("64:ff9b::127.0.0.1")


def test_fallback_matches_product_linear_time():
    adversarial_title = "Laptop " + (",(" * 2500) + " X15"
    start = time.monotonic()
    assert _fallback_matches_product("https://cdn.example.com/laptop-x15.jpg", adversarial_title)
    assert (time.monotonic() - start) < 0.2


def test_config_data_path_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    safe = settings.data_path("nested", "state.json")
    assert safe.startswith(str(tmp_path.resolve()))
    with pytest.raises(ValueError):
        settings.data_path("..", "escape.txt")
    with pytest.raises(ValueError):
        settings.data_path(str(tmp_path.parent / "abs.txt"))


def test_vat_resolver_preserves_99_pricing():
    assert resolve_gross_price(16.80, "", "shop.de", "EUR") == 19.99
    assert resolve_gross_price(16.81, "", "shop.de", "EUR") == 20.00
    assert resolve_gross_price(1092.43, "", "shop.de", "EUR") == 1299.99


def test_split_span_price_not_fused_100x():
    soup = BeautifulSoup(
        '<div id="corePriceDisplay_desktop_feature_div">'
        '  <div class="price-format__large"><span>$</span><span>199</span><span>00</span></div>'
        '</div>',
        "lxml",
    )
    price, _ = UniversalPriceSanitizer.extract_buybox_prices(
        soup, custom_price_selectors=[".price-format__large"], currency="USD", domain="homedepot.com"
    )
    assert price == 199.00


def test_amazon_european_third_party_offer_thousands():
    soup = BeautifulSoup(
        '<div id="olp_feature_div"><span>1 option from €1.299,99</span></div>',
        "lxml",
    )
    assert third_party_offer_price(soup) == 1299.99


def test_alternate_de_direct_pdp_and_rejects_category():
    parser = AlternateDeParser()
    cat_html = '<html><body><h1>iPhone 17 Pro</h1><a class="card productBox" href="/p/1">€999,00</a></body></html>'
    assert parser.parse(cat_html, "https://www.alternate.de/Apple/iPhone-17-Pro") is None

    pdp_html = '<html><body><h1>RTX 5080 OC</h1><div class="product-price">€ 1.199,00</div></body></html>'
    res = parser.parse(pdp_html, "https://www.alternate.de/html/product/123456")
    assert res is not None
    assert res.price == 1199.0
    assert res.currency == "EUR"


def test_bjs_matches_item_id():
    html = (
        '<script>{"description":{"itemId":"3000000123456","available":1,"name":"Dyson V15 Vacuum"},'
        '"itemPrices":{"3000000123456":{"offerPrice":549.99,"priceStrike":649.99}}}</script>'
    )
    res = BjsParser().parse(html, "https://www.bjs.com/product/dyson-vacuum/3000000123456")
    assert res is not None
    assert res.price == 549.99
    assert res.original_price == 649.99


def test_response_classifier_http_418_and_451():
    r418 = ResponseClassifier.classify(418, "<html><body>Unavailable</body></html>", url="https://shop.example/p/1")
    assert r418.category == ResponseCategory.GEO_BLOCK
    r451 = ResponseClassifier.classify(451, "<html><body>Blocked</body></html>", url="https://shop.example/p/1")
    assert r451.category == ResponseCategory.SOFT_BLOCK


@pytest.mark.asyncio
async def test_concurrent_note_seen_page_isolation():
    cascade = ScraperCascade()

    async def worker(i: int):
        html = f"<html><body>product-{i}</body></html>"
        cascade._last_html = html
        await asyncio.sleep(0.005)
        assert cascade._last_html == html

    await asyncio.gather(*(worker(i) for i in range(50)))


def test_malformed_jsonld_repaired_and_extracted():
    html = (
        '<html><head><script type="application/ld+json">'
        '{"@type":"Product","name":"Studio Monitor Pro","offers":{"@type":"Offer","price":"349.50","priceCurrency":"USD",}'
        '</script></head><body><h1>Studio Monitor Pro</h1></body></html>'
    )
    res = extract_schema_jsonld(html, "https://audio.example/p/studio-monitor-pro")
    assert res is not None
    assert res.title == "Studio Monitor Pro"
    assert res.price == 349.50
