"""Tier 1 data: condition, seller, shipping, coupons, validity, unit/subscription price, graded availability (scraper/offer_details.py)."""
import json
import sqlite3
from datetime import datetime

import pytest

from app.scraper import offer_details as od
from app.scraper.base_parser import ScrapedData
from app.scraper.cascade import ScraperCascade
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.stores import get_parser_for_url
from tests.test_price_integrity import _listing_state, seeded_listing  # noqa: F401

URL = "https://www.example-shop.com/p/linen-shirt-navy"


def _ld_html(offer, body="", name="Linen Shirt Navy"):
    node = {"@context": "https://schema.org", "@type": "Product", "name": name, "offers": offer}
    return (f'<html><head><script type="application/ld+json">{json.dumps(node)}</script></head>'
            f'<body><h1>{name}</h1><div id="buybox">{body}</div><p>{"Soft breathable linen. " * 60}</p></body></html>')


def _extract(html):
    return ScraperCascade()._extract_product_from_html(html, URL, "example-shop.com", get_parser_for_url(URL), "L1_HTTPX")[0]


# ── structured data ───────────────────────────────────────────────────────────────────────────────
def test_jsonld_offer_states_everything_it_can():
    offer = {"@type": "Offer", "price": "59.00", "priceCurrency": "USD", "availability": "https://schema.org/LimitedAvailability",
             "itemCondition": "https://schema.org/NewCondition", "priceValidUntil": "2099-12-31",
             "seller": {"@type": "Organization", "name": "Example Shop"},
             "shippingDetails": {"@type": "OfferShippingDetails", "shippingRate": {"@type": "MonetaryAmount", "value": "4.99", "currency": "USD"}}}
    d = extract_schema_jsonld(_ld_html(offer), URL)
    assert (d.condition, d.seller_name, d.seller_type, d.shipping_cost, d.price_valid_until, d.availability_detail) == \
           ("new", "Example Shop", "first_party", 4.99, "2099-12-31", "limited")


def test_jsonld_free_shipping_is_zero_not_unknown():
    offer = {"@type": "Offer", "price": "59.00", "priceCurrency": "USD",
             "shippingDetails": [{"@type": "OfferShippingDetails", "shippingRate": {"value": 0, "currency": "USD"}, "freeShippingThreshold": {"value": "35", "currency": "USD"}}]}
    d = extract_schema_jsonld(_ld_html(offer), URL)
    assert d.shipping_cost == 0.0 and d.free_shipping_threshold == 35.0


def test_missing_fields_stay_unknown_not_defaulted():
    d = extract_schema_jsonld(_ld_html({"@type": "Offer", "price": "59.00", "priceCurrency": "USD"}), URL)
    assert all(getattr(d, f) is None for f in od.OFFER_DETAIL_FIELDS)


def test_shipping_in_another_currency_is_ignored():
    offer = {"@type": "Offer", "price": "59.00", "priceCurrency": "USD", "shippingDetails": {"shippingRate": {"value": "9", "currency": "EUR"}}}
    assert extract_schema_jsonld(_ld_html(offer), URL).shipping_cost is None


@pytest.mark.parametrize("seller,domain,expected", [
    ("Best Buy", "bestbuy.com", "first_party"), ("Amazon.com", "amazon.com", "first_party"), ("Example Shop", "example-shop.com", "first_party"),
    ("QuickDeals LLC", "amazon.com", "marketplace"), ("", "x.com", None), (None, "x.com", None),
])
def test_seller_type(seller, domain, expected):
    assert od.seller_type_for(seller, domain) == expected


def test_a_used_only_page_is_recorded_as_used():
    offer = {"@type": "Offer", "price": "299.00", "priceCurrency": "USD", "itemCondition": "https://schema.org/UsedCondition"}
    assert extract_schema_jsonld(_ld_html(offer), URL).condition == "used"
    assert extract_schema_jsonld(_ld_html({"@type": "Offer", "price": "99", "priceCurrency": "USD"}, name="Sony Headphones (Renewed)"), URL).condition == "refurbished"


# ── visible page text ─────────────────────────────────────────────────────────────────────────────
OFFER = {"@type": "Offer", "price": "59.00", "priceCurrency": "USD"}


@pytest.mark.parametrize("body,cost,threshold", [
    ("<p>Free shipping</p>", 0.0, None),
    ("<p>FREE delivery for Prime members</p>", None, None),             # qualified: not free for everyone
    ("<p>Shipping: $5.99</p>", 5.99, None),
    ("<p>+ $4.50 shipping</p>", 4.5, None),
    ("<p>Free shipping on orders over $35</p>", None, 35.0),         # a threshold is NOT free shipping for this item
    ("<p>Free shipping on all orders</p>", None, None),              # a site-wide banner is not this item's shipping
    ("<p>Ships in 2 days</p>", None, None),
])
def test_shipping_from_page_text(body, cost, threshold):
    d = _extract(_ld_html(OFFER, body))
    assert d.shipping_cost == cost and d.free_shipping_threshold == threshold


def test_structured_shipping_wins_over_page_text():
    offer = dict(OFFER, shippingDetails={"shippingRate": {"value": "2.00", "currency": "USD"}})
    assert _extract(_ld_html(offer, "<p>Free shipping</p>")).shipping_cost == 2.0


@pytest.mark.parametrize("body,code,pct,amount", [
    ("<p>Save $5.00 with coupon</p>", None, None, 5.0),
    ("<p>Extra 10% off with code SAVE10</p>", "SAVE10", 10.0, None),
    ("<p>Clip coupon: save 15%</p>", None, 15.0, None),
    ("<p>Use code WELCOME20 for 20% off your first order</p>", "WELCOME20", None, None),   # conditional: shown, but no derived price
])
def test_coupons(body, code, pct, amount):
    d = _extract(_ld_html(OFFER, body))
    assert d.coupon_text and (d.coupon_code, d.coupon_discount_pct, d.coupon_discount_amount) == (code, pct, amount)


def test_no_coupon_when_the_page_has_none_and_related_blocks_are_ignored():
    d = _extract(_ld_html(OFFER, '<p>Add to cart</p><section class="related-products"><p>Save $50 with coupon on socks</p></section>'))
    assert d.coupon_text is None


def test_buybox_seller_line_unit_price_and_subscription():
    body = "<span id='merchant-info'>Ships from Amazon. Sold by QuickDeals LLC and Fulfilled by Amazon.</span><p>($0.25 / ounce)</p><p>Subscribe & Save $44.99</p>"
    d = _extract(_ld_html(OFFER, body))
    assert d.seller_name == "QuickDeals LLC" and d.seller_type == "marketplace"
    assert d.unit_price_text and "0.25" in d.unit_price_text and d.subscription_price == 44.99


# ── derived prices ────────────────────────────────────────────────────────────────────────────────
def test_landed_and_coupon_price():
    assert od.landed_price(59.0, 4.99) == 63.99 and od.landed_price(59.0, 0.0) == 59.0 and od.landed_price(59.0, None) is None
    assert od.coupon_price(100.0, 10.0, None) == 90.0 and od.coupon_price(100.0, None, 5.0) == 95.0
    assert od.coupon_price(100.0, None, None) is None and od.coupon_price(100.0, 150.0, None) is None and od.coupon_price(10.0, None, 25.0) is None


def test_price_expiry():
    now = datetime(2026, 10, 2)
    assert od.is_expired("2026-10-01", now) and not od.is_expired("2026-10-02", now) and not od.is_expired(None, now) and not od.is_expired("soon", now)


def test_merge_prefers_the_first_source_that_states_a_field():
    assert od.merge_details({"shipping_cost": 2.0}, {"shipping_cost": 0.0, "condition": "used"}) == {"shipping_cost": 2.0, "condition": "used"}


def _use_real_db():
    """The `client` fixture serves an in-memory DB; these tests seed the app's real (isolated) DB, so point the API at it."""
    from app.core.database import AsyncSessionLocal, get_db
    from app.main import app

    async def real_db():
        async with AsyncSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = real_db


# ── persistence ───────────────────────────────────────────────────────────────────────────────────
async def _run(monkeypatch, product_id, data):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    async def slot(_d):
        return None

    async def scrape(_u):
        return data, "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", slot)
    monkeypatch.setattr(scraper_cascade, "scrape", scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    await scheduler.check_single_product(product_id)


async def _make_due(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as s:
        (await s.get(StoreProduct, listing_id)).last_scraped_at = None
        await s.commit()


async def _listing(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as s:
        return await s.get(StoreProduct, listing_id)


def _scraped(**kw):
    d = ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD")
    for k, v in kw.items():
        setattr(d, k, v)
    return d


@pytest.mark.asyncio
async def test_scheduler_stores_and_clears_offer_details(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _run(monkeypatch, product_id, _scraped(shipping_cost=4.99, condition="new", coupon_code="SAVE10", coupon_discount_pct=10.0, seller_type="first_party"))
    row = await _listing(listing_id)
    assert (row.shipping_cost, row.condition, row.coupon_code, row.coupon_discount_pct, row.seller_type) == (4.99, "new", "SAVE10", 10.0, "first_party")

    await _make_due(listing_id)
    await _run(monkeypatch, product_id, _scraped(condition="new"))            # the promo and the shipping line are gone from the page
    row = await _listing(listing_id)
    assert row.coupon_code is None and row.shipping_cost is None and row.condition == "new"      # an ended coupon must not linger


@pytest.mark.asyncio
async def test_condition_guard_refuses_to_reprice_a_new_listing_from_a_used_offer(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _run(monkeypatch, product_id, _scraped(condition="new"))
    await _make_due(listing_id)
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=40.0, currency="USD", condition="used"))
    price, error, _ = await _listing_state(listing_id)
    assert price == 100.0                                                                         # untouched by the used-condition reading


# ── API payload, search, migration, consensus, cache ──────────────────────────────────────────────
@pytest.mark.asyncio
async def test_product_payload_exposes_landed_and_coupon_prices(seeded_listing, monkeypatch, client):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _run(monkeypatch, product_id, _scraped(shipping_cost=5.0, coupon_discount_pct=10.0, price_valid_until="2000-01-01", seller_name="Example Shop"))
    _use_real_db()
    resp = await client.get(f"/api/v1/products/{product_id}")
    assert resp.status_code == 200
    listing = resp.json()["listings"][0]
    assert listing["shipping_cost"] == 5.0 and listing["landed_price"] == 105.0 and listing["coupon_price"] == 90.0
    assert listing["price_offer_expired"] is True and listing["seller_name"] == "Example Shop" and listing["condition"] is None


@pytest.mark.asyncio
async def test_search_best_price_compares_in_one_currency_and_prefers_new(seeded_listing, client):  # noqa: F811
    from app.core.database import AsyncSessionLocal
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.enums import CountryCode, StoreStatus, StoreTier

    product_id, listing_id = seeded_listing
    async with AsyncSessionLocal() as s:
        store2 = Store(name="India Shop", domain="india-shop.example", slug="india-shop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED)
        s.add(store2)
        await s.flush()
        s.add(StoreProduct(product_id=product_id, store_id=store2.id, url="https://india-shop.example/w", current_price=4999.0, currency="INR", in_stock=True))   # ~ USD 60
        store3 = Store(name="Used Shop", domain="used-shop.example", slug="used-shop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED)
        s.add(store3)
        await s.flush()
        s.add(StoreProduct(product_id=product_id, store_id=store3.id, url="https://used-shop.example/used", current_price=10.0, currency="USD", in_stock=True, condition="used"))
        await s.commit()
    _use_real_db()
    resp = await client.get("/api/v1/search?q=Sanity")
    assert resp.status_code == 200
    item = resp.json()[0]
    # raw min() would have said 10 (the used listing) or 100 vs 4999 -> 100; correctly: the USD 100 listing vs INR 4999 (about USD 60) wins
    assert item["currency"] == "INR" and item["best_price"] == 4999.0


def test_existing_sqlite_databases_get_every_offer_detail_column(tmp_path, monkeypatch):
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine
    import app.main as main_module

    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE store_products (id INTEGER PRIMARY KEY, product_id INTEGER, store_id INTEGER, url TEXT)")
    con.commit(); con.close()

    async def go():
        eng = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
        monkeypatch.setattr(main_module, "engine", eng)
        try:
            await main_module.init_database()
        except Exception:
            pass
        await eng.dispose()

    asyncio.get_event_loop_policy().new_event_loop().run_until_complete(go())
    cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(store_products)")}
    assert set(od.OFFER_DETAIL_FIELDS) <= cols


def test_consensus_merge_keeps_offer_details():
    from app.scraper.html_product_engine import _merge_fields
    winner = ScrapedData(title="Linen Shirt Navy", price=59.0)
    other = ScrapedData(title="Linen Shirt Navy", price=59.0)
    other.shipping_cost, other.coupon_code = 3.0, "SAVE5"
    merged = _merge_fields(winner, [winner, other])
    assert merged.shipping_cost == 3.0 and merged.coupon_code == "SAVE5"


@pytest.mark.asyncio
async def test_cache_roundtrip_keeps_offer_details():
    from app.scraper.polite_scraper import ScrapeCache
    cache = ScrapeCache()
    cache.redis_client = None
    d = ScrapedData(title="Linen Shirt Navy", price=59.0)
    d.shipping_cost, d.seller_type = 0.0, "first_party"
    await cache.set(URL, d)
    got = await cache.get(URL)
    assert got.shipping_cost == 0.0 and got.seller_type == "first_party"


# ── false positives found by running the extractor on real store pages ────────────────────────────
def test_an_amount_in_another_currency_is_not_this_pages_amount():
    """myprotein.co.in (INR) says 'Free shipping over £40': that was stored as an INR 40 threshold."""
    body = "<p>Add to basket</p><p>Free shipping over £40 & free returns</p>"
    d = _extract(_ld_html(dict(OFFER, priceCurrency="INR"), body))
    assert d.free_shipping_threshold is None
    assert od.money_matches_currency("£40", "GBP") and not od.money_matches_currency("£40", "INR")
    assert od.money_matches_currency("$35", "USD") and od.money_matches_currency("$35", "CAD") and not od.money_matches_currency("₹35", "USD")
    assert od.money_matches_currency("40", "INR")                                         # no marker: cannot tell, accepted
    assert _extract(_ld_html(OFFER, "<p>Free shipping over $35</p>")).free_shipping_threshold == 35.0


def test_conditional_promotions_are_text_only_never_a_derived_price():
    body = "<p>EXTRA 5% OFF ABOVE ₹5K | 10% OFF ABOVE ₹10K</p>"
    d = _extract(_ld_html(dict(OFFER, priceCurrency="INR"), body))
    assert d.coupon_text and d.coupon_discount_pct is None and od.coupon_price(59.0, d.coupon_discount_pct, d.coupon_discount_amount) is None


def test_site_wide_text_outside_a_buybox_is_ignored():
    html = _ld_html(OFFER).replace('<div id="buybox"></div>', "")
    html = html.replace("<body>", "<body><div class='promo-bar'>Free shipping! Save $10 with coupon. Sold by Everyone</div>")
    d = _extract(html)
    assert d.shipping_cost is None and d.coupon_text is None and d.seller_name is None        # no buy-box container -> say nothing


def test_unit_price_ends_at_a_word_boundary():
    d = _extract(_ld_html(OFFER, "<p>₹146.98/serving</p><p>$2.00/Lip balm</p>"))
    assert d.unit_price_text == "₹146.98/serving"


def test_amazon_delivery_block_outside_merchant_info_gives_shipping():
    from app.scraper.offer_details import details_from_html
    html = ('<html><body><h1>x</h1><div id="desktop_buybox"><div id="mir-layout-DELIVERY_BLOCK-slot-PRIMARY"><span>EUR 33.00 delivery <b>Thursday, 29 October</b>.'
            ' Order within 7 hrs</span></div><div id="merchant-info">Shipper / Seller Amazon</div></div></body></html>')
    out = details_from_html(html, "EUR", "amazon.de")
    assert out["shipping_cost"] == 33.0


def test_return_window_is_read_from_the_buy_box_text_only_when_a_number_of_days_is_stated():
    from app.scraper.offer_details import details_from_html
    page = '<html><body><h1>x</h1><div id="buybox"><span>{}</span></div></body></html>'
    assert details_from_html(page.format("Returns Returnable if requested within 14 days of receipt"), "USD", "s.com")["return_days"] == 14
    assert details_from_html(page.format("30-day free returns on this item"), "USD", "s.com")["return_days"] == 30
    assert "return_days" not in details_from_html(page.format("Returns: see our policy"), "USD", "s.com")


def test_inr_shipping_above_five_hundred_is_a_normal_fee():
    from app.scraper.offer_details import details_from_html
    html = '<html><body><h1>x</h1><div id="desktop_buybox"><span>INR 3,401.11 delivery Thursday</span></div></body></html>'
    assert details_from_html(html, "INR", "amazon.in")["shipping_cost"] == 3401.11


def test_used_offer_states_how_used_it_is():
    from app.scraper.offer_details import condition_grade_from_text, details_from_html
    page = '<html><body><h1>Apple iPhone 17 Pro</h1><div id="buybox">Buy Used : EUR 1,104.83 Used: Very Good | Sold by Amazon RetourDeals</div></body></html>'
    out = details_from_html(page, "EUR", "amazon.nl")
    assert out["condition"] == "used" and out["condition_grade"] == "very good"
    assert condition_grade_from_text("Apple iPhone 14 Pro [~Refurbished: As new]") == "as new"
    new_page = '<html><body><h1>Apple iPhone 17 Pro</h1><div id="buybox">Sold by Amazon</div></body></html>'
    assert "condition" not in details_from_html(new_page, "EUR", "amazon.nl")           # new items say nothing


def test_title_condition_needs_an_explicit_marker():
    from app.scraper.offer_details import condition_from_title as c
    assert c("Brand new, feels like new skin care") is None and c("New - Open box deals on accessories") is None
    assert c("Compatible with Pixel 9 cases used by many") is None
    assert c("Apple iPhone 14 Pro (Space Black) [~Refurbished: As new]") == "refurbished" and c("Used - Apple iPhone") == "used"


def test_real_product_photos_are_not_rejected_by_look_alike_names():
    from app.services.image_resolver import is_valid_product_image_url as ok
    for u in ("https://x.com/closet-organizer-white.jpg", "https://x.com/sprite-zero-12-pack.jpg", "https://store.google.com/pixel_8a/hero.jpg",
              "https://x.com/xbox-icon-controller-edition.jpg", "https://x.com/cartridge-black.jpg"):
        assert ok(u)
    assert not ok("https://walmart.com/akam/13/pixel_3a2cf1e1") and not ok("https://x.com/close.png")
