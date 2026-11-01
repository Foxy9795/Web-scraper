import json

import pytest

from app.api.extension import _page_is_gone
from app.services import change_feed, store_ban
from app.services.arrivals_categories import classify


CYBERPORT_404 = "<html><head><title>Oops | Cyberport</title></head><body><nav>Apple Notebook Gaming</nav><h1>404 - Oops!</h1><h2>Page not found</h2><a href='/'>To the homepage</a></body></html>"
HOKA_BAN = "<html><body><h1>Access is temporarily restricted</h1><p>We detected unusual activity from your device or network.</p></body></html>"


def test_a_404_page_with_a_generic_title_is_gone():
    assert _page_is_gone(CYBERPORT_404) is True


def test_a_product_page_is_never_gone_even_if_it_says_404_in_a_footer():
    page = "<html><head><title>Phone X</title></head><body>" + "<p>x</p>" * 50 + '<script type="application/ld+json">{"@type":"Product"}</script><p>Error 404 page not found elsewhere</p></body></html>'
    assert _page_is_gone(page) is False


def test_ban_page_is_recognised_and_remembered(tmp_path, monkeypatch):
    monkeypatch.setattr(store_ban, "_file", lambda: str(tmp_path / "banned_hosts.json"))
    assert store_ban.looks_banned(HOKA_BAN)
    assert not store_ban.looks_banned("<html>" + "a" * 100 + "</html>")
    assert not store_ban.is_banned("https://www.example-shop.com/p/1")
    store_ban.mark("https://www.example-shop.com/p/1", "test")
    assert store_ban.is_banned("https://www.example-shop.com/other")
    assert json.loads((tmp_path / "banned_hosts.json").read_text(encoding="utf-8"))["example-shop.com"]["why"] == "test"


def test_hoka_is_banned_from_the_seed_list(tmp_path, monkeypatch):
    monkeypatch.setattr(store_ban, "_file", lambda: str(tmp_path / "none.json"))
    assert store_ban.is_banned("https://www.hoka.com/en/us/mens-everyday/clifton-9/1127895.html")
    assert not store_ban.is_banned("https://www.hokaone.example/")


def test_removal_is_logged_with_a_date(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    monkeypatch.setattr(store_ban, "settings", NS(data_path=lambda *parts: str(tmp_path.joinpath(*parts))))
    store_ban.log_removal(NS(id=7, product_id=3, url="https://s.example/p", current_price=9.5, currency="EUR"), "page_gone_404")
    files = list((tmp_path / "removals").glob("*.jsonl"))
    assert len(files) == 1 and json.loads(files[0].read_text(encoding="utf-8").splitlines()[0])["listing_id"] == 7


def test_amazon_browser_read_in_the_visitors_currency_is_converted_at_the_live_rate(monkeypatch):
    import time

    from app.scraper.base_parser import ScrapedData
    from app.scraper.trust import validate_scraped
    from app.services import currency
    monkeypatch.setattr(currency, "_FX_IS_LIVE", True)                       # a stored conversion needs rates fetched within 48 h
    monkeypatch.setattr(currency, "_FX_CACHE_TIMESTAMP", time.time() - 600)
    d = ScrapedData(title="ASUS Dual GeForce RTX 5060 Ti 16GB", price=92852.32, currency="INR", price_source="BROWSER_EXTENSION")
    clean, verdict = validate_scraped(d, "https://www.amazon.co.uk/dp/B0F7WB6LSH", "amazon.co.uk")
    assert clean is not None, getattr(verdict, "reason", "")
    assert clean.currency == "GBP" and 500 < clean.price < 2000      # INR 92,852 is about GBP 975 at the live rate; never left as GBP 92,852


def test_amazon_browser_read_in_the_visitors_currency_is_rejected_when_the_rates_are_stale(monkeypatch):
    from app.scraper.base_parser import ScrapedData
    from app.scraper.trust import validate_scraped
    from app.services import currency
    monkeypatch.setattr(currency, "_FX_IS_LIVE", False)
    d = ScrapedData(title="ASUS Dual GeForce RTX 5060 Ti 16GB", price=92852.32, currency="INR", price_source="BROWSER_EXTENSION")
    clean, _verdict = validate_scraped(d, "https://www.amazon.co.uk/dp/B0F7WB6LSH", "amazon.co.uk")
    assert clean is None                      # built-in or old rates never become a stored price


def test_change_counter_moves_only_on_committed_changes():
    before = change_feed.version()["version"]
    change_feed.bump()
    assert change_feed.version()["version"] == before + 1


@pytest.mark.parametrize("title,domain,expected", [
    ("Stand mixer 5L", "kitchen.example", None),
    ("Midi dress black", "shop.example", "fashion"),
    ("Apple iPhone 16 128GB", "musicmagpie.co.uk", "electronics"),
    ("Studiomaster CLUB XS 10+ 10-Channel Portable Compact Mixing Console", "sterlingmusic.in", "art"),
    ("Yamaha digital piano P-45", "shop.example", "art"),
    ("Xbox Wireless Controller", "bestbuy.com", "electronics"),
])
def test_category_table(title, domain, expected):
    assert classify(title, "", [], domain) == expected


def test_data_catalog_describes_every_entry(tmp_path):
    from app.services.data_catalog import build_catalog
    (tmp_path / "products").mkdir()
    (tmp_path / "products" / "a.json").write_text("{}", encoding="utf-8")
    (tmp_path / "banned_hosts.json").write_text("{}", encoding="utf-8")
    (tmp_path / "mystery").mkdir()
    catalog = build_catalog(str(tmp_path))
    rows = {r["name"]: r for r in catalog["entries"]}
    assert rows["products/"]["files"] == 1 and rows["products/"]["newest"]
    assert "Stores that blocked" in rows["banned_hosts.json"]["what"]
    assert "not described yet" in rows["mystery/"]["what"]      # an undocumented folder is called out, never silently skipped
    assert (tmp_path / "CATALOG.md").read_text(encoding="utf-8").startswith("# PriceHound data catalog")


@pytest.mark.asyncio
async def test_alert_delivery_retries_then_logs_without_addresses(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from app.services import notify
    monkeypatch.setattr(notify, "settings", NS(data_path=lambda *parts: str(tmp_path.joinpath(*parts)), EMAIL_FROM="x@example.com"))
    monkeypatch.setattr(notify, "ALERT_RETRY_WAITS", (0.0, 0.0))
    calls = {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        return calls["n"] >= 3

    monkeypatch.setattr(notify, "_dispatch_once", flaky)
    assert await notify.dispatch_alert("telegram", "Phone X", 10.0, 9.0, "Shop", "https://s.example/p", "USD", "me@example.com", "123456", None) is True
    lines = [json.loads(x) for x in next((tmp_path / "alert_log").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert [r["attempt"] for r in lines] == [1, 2, 3] and [r["ok"] for r in lines] == [False, False, True]
    assert "me@example.com" not in json.dumps(lines) and "123456" not in json.dumps(lines)


@pytest.mark.parametrize("url,listing", [
    ("https://www.breuninger.com/de/anniversary/anniversary-campaign-women/", True),
    ("https://www.umart.com.au/product-keyword/10000mAh", True),
    ("https://www.umart.com.au/product/some-power-bank-1234567", False),
    ("https://www.example.com/p/black-friday-campaign-mug-12345678", False),
])
def test_campaign_and_keyword_pages_are_listings(url, listing):
    from app.scraper.trust import is_listing_url
    assert is_listing_url(url) is listing


_PAGE = "<html><head><title>Product</title></head><body>" + "<p>filler text for the product page</p>" * 30 + "{body}</body></html>"


@pytest.mark.parametrize("word,expected", [
    ("品切れ", False), ("缺货", False), ("売り切れ", False), ("нет в наличии", False), ("stok habis", False), ("hết hàng", False),
    ("품절", False), ("स्टॉक में नहीं", False), ("สินค้าหมด", False), ("εξαντλήθηκε", False), ("stokta yok", False),
])
def test_out_of_stock_wording_in_many_languages(word, expected):
    from app.scraper.stock_signals import infer_stock_from_page
    assert infer_stock_from_page(_PAGE.format(body=f"<div class='stock'>{word}</div>")) is expected


@pytest.mark.parametrize("label", ["加入购物车", "в корзину", "tambah ke keranjang", "thêm vào giỏ hàng", "장바구니", "अभी खरीदें", "เพิ่มลงตะกร้า", "προσθήκη στο καλάθι"])
def test_add_to_cart_wording_in_many_languages_means_in_stock(label):
    from app.scraper.stock_signals import infer_stock_from_page
    assert infer_stock_from_page(_PAGE.format(body=f"<button type='button'>{label}</button>")) is True


def test_out_of_stock_word_with_a_cart_button_is_not_called_out_of_stock():
    from app.scraper.stock_signals import infer_stock_from_page
    assert infer_stock_from_page(_PAGE.format(body="<span>缺货</span><button>加入购物车</button>")) is None


_STREAMED = ("<html><head><title>Hair Oil</title></head><body>" + "<p>filler text for the page body</p>" * 40
             + '<div hidden id="S:0"><p>In stock · dispatched in 1-4 working days.</p><button type="button">Add to bag · ₹311</button></div>'
             + "<script>$RC=function(){}</script></body></html>")


def test_react_streaming_segments_are_visible_content_not_hidden_templates():
    from bs4 import BeautifulSoup
    from app.scraper.stock_signals import has_active_purchase_control, visible_text_contains, IN_STOCK_PHRASES
    soup = BeautifulSoup(_STREAMED, "html.parser")
    assert has_active_purchase_control(soup) is True
    assert visible_text_contains(soup, IN_STOCK_PHRASES) is True
    plain_hidden = _STREAMED.replace('<div hidden id="S:0">', '<div hidden id="promo-template">')
    assert has_active_purchase_control(BeautifulSoup(plain_hidden, "html.parser")) is False      # an ordinary hidden template stays hidden


def test_schema_out_of_stock_is_overridden_only_by_strong_visible_evidence():
    from app.scraper.stock_signals import visible_evidence_overrides_schema_out_of_stock as over
    assert over(_STREAMED) is True
    no_phrase = _STREAMED.replace("In stock · dispatched in 1-4 working days.", "Fast delivery")
    assert over(no_phrase) is False      # a buy button alone is not enough (4 truly out-of-stock pages have one)
    with_oos = _STREAMED.replace("Fast delivery", "") .replace("<button", "<span>Sold out</span><button")
    assert over(with_oos) is False
