"""Schiit, GOAT and Google Store resolvers (scraper/resolvers_noprice.py): trimmed copies of the responses the stores' own pages receive; identity by the URL's slug."""
import copy

from app.scraper.resolvers_noprice import (
    gmarket_goodscode, goat_slug, goat_template, google_store_product, parse_gmarket_item, parse_goat_buy_bar, parse_google_store_page, parse_schiit_family, schiit_slug,
)

SCHIIT_URL = "https://www.schiit.com/products/vestri"
SCHIIT = {"product_family": {
    "id": 67, "slug": "vestri", "sku": "VESTRI", "name": "Vestri", "is_active": True, "base_price_cents": 9900, "price_label": "$99",
    "summary_image_url": "https://example.test/v.jpg",
    "products": [{"id": 185, "sku": "VESTRI", "price_cents": 9900, "currency": "USD", "is_bstock": False, "is_active": True, "in_stock": True}],
}}


def test_schiit_slug():
    assert schiit_slug(SCHIIT_URL) == "vestri"
    assert schiit_slug("https://www.schiit.com/products/all") == "all"   # the API answers 'not found' for it: no result
    assert schiit_slug("https://www.schiit.com/about") is None
    assert schiit_slug("https://www.example.com/products/vestri") is None


def test_schiit_family_price_and_identity():
    d = parse_schiit_family(SCHIIT, "vestri", SCHIIT_URL)
    assert d.price == 99.0 and d.currency == "USD" and d.title == "Vestri" and d.identity_verified and d.in_stock and d.in_stock_known
    assert parse_schiit_family(SCHIIT, "bifrost-3", SCHIIT_URL) is None            # another family
    assert parse_schiit_family({"error": "not found"}, "vestri", SCHIIT_URL) is None


def test_schiit_family_refuses_inconsistent_or_unavailable():
    bad = copy.deepcopy(SCHIIT)
    bad["product_family"]["products"][0]["price_cents"] = 12900   # base price and its only product disagree
    assert parse_schiit_family(bad, "vestri", SCHIIT_URL) is None
    gone = copy.deepcopy(SCHIIT)
    gone["product_family"]["products"][0]["in_stock"] = False
    d = parse_schiit_family(gone, "vestri", SCHIIT_URL)
    assert d.price is None and d.in_stock is False and d.in_stock_known
    inactive = copy.deepcopy(SCHIIT)
    inactive["product_family"]["is_active"] = False
    assert parse_schiit_family(inactive, "vestri", SCHIIT_URL) is None


GOAT_URL = "https://www.goat.com/sneakers/air-jordan-4-retro-rare-air-tour-yellow-io2463-102"
GOAT_HTML = ('<script>{"productTemplate":{"brandName":"Air Jordan","id":1709894,"name":"Air Jordan 4 Retro \'Rare Air - Tour Yellow\' 2026",'
             '"sku":"IO2463 102","slug":"air-jordan-4-retro-rare-air-tour-yellow-io2463-102","specialDisplayPriceCents":22000}}</script>')


def ask(cents, condition="new_no_defects", currency="USD"):
    return {"shoeCondition": condition, "lowestPriceCents": {"currency": currency, "amount": cents, "amountUsdCents": cents}}


def test_goat_template_needs_the_urls_own_slug():
    assert goat_slug(GOAT_URL) == "air-jordan-4-retro-rare-air-tour-yellow-io2463-102"
    assert goat_slug("https://www.goat.com/brand/air-jordan") is None
    t = goat_template(GOAT_HTML, goat_slug(GOAT_URL))
    assert t["id"] == "1709894" and t["name"].startswith("Air Jordan 4 Retro")
    assert goat_template(GOAT_HTML, "some-other-shoe") is None
    assert goat_template("<html></html>", "x") is None


def test_goat_buy_bar_lowest_new_ask():
    t = goat_template(GOAT_HTML, goat_slug(GOAT_URL))
    d = parse_goat_buy_bar([ask(16200), ask(15900), ask(14000, "new_with_defects"), ask(0)], t, GOAT_URL)
    assert d.price == 159.0 and d.currency == "USD" and d.condition == "new" and d.identity_verified and d.in_stock
    assert parse_goat_buy_bar([], t, GOAT_URL) is None
    assert parse_goat_buy_bar([ask(14000, "new_with_defects")], t, GOAT_URL) is None   # no new, no-defect ask: nothing to report
    assert parse_goat_buy_bar([ask(16200), ask(15900, currency="EUR")], t, GOAT_URL) is None   # mixed currencies are refused


GSTORE_URL = "https://store.google.com/us/product/pixel_10_pro?hl=en-US"
GSTORE_HTML = ('<html><head><title>Pixel 10 Pro &amp; Pixel 10 Pro XL</title></head><body>'
               '<div class="WZY98b" data-test="price">From $749<span class="azBNJd">$999</span></div></body></html>')


def test_google_store_price_block():
    assert google_store_product(GSTORE_URL) and not google_store_product("https://store.google.com/us/")
    d = parse_google_store_page(GSTORE_HTML, GSTORE_URL)
    assert d.price == 749.0 and d.original_price == 999.0 and d.currency == "USD" and d.title.startswith("Pixel 10 Pro")
    assert d.price_source == "PAGE_DOM" and not d.identity_verified
    inr = GSTORE_HTML.replace("From $749", "From ₹79,999").replace("$999", "₹1,09,999")
    d2 = parse_google_store_page(inr, "https://store.google.com/in/product/pixel_10_pro?hl=en-IN")
    assert d2.currency == "INR" and d2.price == 79999.0


def test_google_store_refuses_ambiguous_blocks():
    assert parse_google_store_page("<title>x</title><p>no price</p>", GSTORE_URL) is None
    mixed = GSTORE_HTML.replace("$999", "£999")
    assert parse_google_store_page(mixed, GSTORE_URL) is None   # two currencies in one block


GM_URL = "https://global.gmarket.co.kr/item?goodscode=3054987634"
GM_HTML = ('<script id="__NEXT_DATA__" type="application/json">{"props":{"orderItemData":{"data":{"goods":{"goodsCode":"3054987634","goodsName":"Coupon Price/1 Day Only","sellPrice":20900},'
           '"related":[{"goodsCode":"2473467172","goodsName":"RICE CAKE","sellPrice":18900}]}}}}</script>')


def test_gmarket_goods_record_for_the_urls_own_goodscode():
    assert gmarket_goodscode(GM_URL) == "3054987634" and gmarket_goodscode("https://global.gmarket.co.kr/item?goodsCode=3054987634") == "3054987634"
    assert gmarket_goodscode("https://category.gmarket.co.kr/listview/L100000103.aspx") is None
    d = parse_gmarket_item(GM_HTML, "3054987634", GM_URL)
    assert d.price == 20900.0 and d.currency == "KRW" and d.title == "Coupon Price/1 Day Only" and d.identity_verified
    assert parse_gmarket_item(GM_HTML, "9999999999", GM_URL) is None            # another item's record is not this page's
    assert parse_gmarket_item("<html></html>", "3054987634", GM_URL) is None
    assert parse_gmarket_item(GM_HTML.replace('"sellPrice":20900', '"sellPrice":0'), "3054987634", GM_URL) is None
