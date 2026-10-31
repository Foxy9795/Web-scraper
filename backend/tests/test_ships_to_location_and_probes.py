"""Location facts are not stock facts; Amazon is read with the delivery location set (never solving a check page); Flipkart / Walmart ratings; extension ratings."""
import asyncio
import json
import types

import pytest
from sqlalchemy import select

from app.scraper import enterprise_api_resolvers as ear
from app.scraper import market_view as mv
from app.scraper.stores import get_parser_for_url
from app.services import market_views as mvs
from app.services import store_delivery as sd

AMZ = "https://www.amazon.com/dp/B0FAKELOC01"
CANNOT = """<html><body><span id="glow-ingress-line2">New York 10001</span><span id="productTitle">Widget Pro 500</span>
<div id="availability"><span>This item cannot be shipped to your selected delivery location. Please choose a different delivery location.</span></div></body></html>"""
CANNOT_OOS_BOX = """<html><body><span id="glow-ingress-line2">London W1</span><span id="productTitle">Widget Pro 500</span>
<div id="outOfStock"><span>This item cannot be shipped to your selected delivery location.</span></div></body></html>"""
REALLY_OOS = """<html><body><span id="productTitle">Widget Pro 500</span><div id="availability"><span>Currently unavailable. We don't know when or if this item will be back in stock.</span></div></body></html>"""
NO_OFFER = """<html><body><span id="productTitle">Widget Pro 500</span><div id="outOfStockBuyBox_feature_div"><span>No featured offers available</span></div></body></html>"""
PRICED_PAGE = """<html><body><span id="glow-ingress-line2">New York 10001</span><span id="productTitle">Widget Pro 500</span>
<div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">$49.99</span></span></div>
<div id="availability"><span>In stock</span></div><input id="add-to-cart-button" type="submit"></body></html>"""
INGEST_PAGE = PRICED_PAGE.replace("<html><body>", '<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Widget Pro 500 Smart Speaker","sku":"W500",'
                                  '"offers":{"@type":"Offer","price":"49.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head><body>')


# ── 1. a can't-ship notice is a location fact, not out of stock ────────────────────────────────────────────────────────────────────────────────
def test_cannot_be_shipped_is_recorded_as_location_and_stock_stays_unknown():
    data = get_parser_for_url(AMZ).parse(CANNOT, AMZ)
    assert data.ships_to_location is False and data.location_used == "New York 10001"
    assert data.in_stock_known is False and data.stock_status == "unknown"
    assert data.price is None


def test_cannot_be_shipped_inside_an_out_of_stock_box_is_still_a_location_fact():
    data = get_parser_for_url(AMZ).parse(CANNOT_OOS_BOX, AMZ)
    assert data.ships_to_location is False and data.in_stock_known is False and data.location_used == "London W1"


def test_real_out_of_stock_wording_still_marks_out_of_stock():
    data = get_parser_for_url(AMZ).parse(REALLY_OOS, AMZ)
    assert data.in_stock is False and data.in_stock_known is True and data.ships_to_location is None


def test_no_featured_offers_alone_is_unknown_stock_not_out_of_stock():
    data = get_parser_for_url(AMZ).parse(NO_OFFER, AMZ)
    assert data.in_stock_known is False and data.price is None


def test_india_parser_has_the_same_rule():
    url = "https://www.amazon.in/dp/B0FAKELOC02"
    data = get_parser_for_url(url).parse(CANNOT, url)
    assert data.ships_to_location is False and data.in_stock_known is False and data.currency == "INR"


def test_legacy_amazon_parsers_follow_the_rule_too():
    from app.scraper.parsers.amazon_in import AmazonINParser
    from app.scraper.parsers.amazon_us import AmazonUSParser
    for parser, url in ((AmazonUSParser(), AMZ), (AmazonINParser(), "https://www.amazon.in/dp/B0FAKELOC03")):
        data = parser.parse(CANNOT, url)
        assert data is not None and data.ships_to_location is False and data.in_stock_known is False and data.price is None


@pytest.mark.asyncio
async def test_persisting_a_cannot_ship_reading_keeps_stock_and_price_and_records_the_location(db_session):
    from app.scraper.base_parser import ScrapedData
    from app.services.product_ingestion import ProductIngestionService
    priced = ScrapedData(title="Widget Pro 500 Smart Speaker", price=49.99, currency="USD", in_stock=True, in_stock_known=True, price_source="PAGE_DOM")
    _, listing, _ = await ProductIngestionService.persist_scraped(db_session, AMZ, "amazon.com", priced, "L1")
    assert listing.ships_to_location is None
    nope = ScrapedData(title="Widget Pro 500 Smart Speaker", price=None, ships_to_location=False, location_used="New York 10001")
    _, again, _ = await ProductIngestionService.persist_scraped(db_session, AMZ, "amazon.com", nope, "L1")
    assert again.id == listing.id and again.ships_to_location is False and again.location_used == "New York 10001"
    assert again.in_stock is True and again.current_price == 49.99
    # a later priced reading with no notice clears the old can't-ship fact
    _, third, _ = await ProductIngestionService.persist_scraped(db_session, AMZ, "amazon.com", priced, "L1")
    assert third.ships_to_location is None


@pytest.mark.asyncio
async def test_extension_ingest_of_a_cannot_ship_page_does_not_flip_stock(client, db_session):
    from app.models.store_product import StoreProduct
    first = (await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": INGEST_PAGE})).json()
    assert first["success"] is True
    again = (await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": CANNOT})).json()
    assert again["success"] is True and again["reason"] == "cannot_ship_to_location"
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    await db_session.refresh(listing)
    assert listing.in_stock is True and listing.ships_to_location is False and listing.location_used == "New York 10001"
    detail = (await client.get(f"/api/v1/products/{first['product_id']}")).json()["listings"][0]
    assert detail["ships_to_location"] is False and detail["location_used"] == "New York 10001"


def test_migration_adds_nullable_columns_and_the_probe_table():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "migrations" / "versions" / "0012_ships_to_location_probe_locations.py"
    spec = importlib.util.spec_from_file_location("m0012", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "0011_price_confirmations" and len(mod.revision) <= 32
    from app.models.store_product import StoreProduct
    assert StoreProduct.__table__.c.ships_to_location.nullable and StoreProduct.__table__.c.location_used.nullable


# ── 2. amazon_with_location ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, text="", status=200):
        self.text, self.status_code = text, status


class _FakeSession:
    """Records requests; answers the product page with `pages` in order and the address change with 200."""
    log: list = []

    def __init__(self, pages, cookies=None, post_text="{}"):
        self.pages, self.sent_cookies, self.post_text = list(pages), cookies, post_text
        self.cookies = types.SimpleNamespace(jar=[types.SimpleNamespace(name="session-id", value="abc")])

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, **k):
        _FakeSession.log.append(("GET", url, None))
        return _Resp(self.pages.pop(0) if len(self.pages) > 1 else self.pages[0])

    async def post(self, url, json=None, **k):
        _FakeSession.log.append(("POST", url, json))
        return _Resp(self.post_text)


TOKEN_PAGE = '<html><body><script>{"anti-csrftoken-a2z":"tok123"}</script>%s</body></html>'


@pytest.fixture(autouse=False)
def fake_amazon(monkeypatch):
    mv._jars.clear()
    _FakeSession.log = []

    def install(pages, post_text="{}"):
        monkeypatch.setattr(mv, "_new_session", lambda cookies=None: _FakeSession(pages, cookies, post_text))
    return install


@pytest.mark.asyncio
async def test_same_country_uses_the_address_change_with_the_postcode(fake_amazon):
    fake_amazon([TOKEN_PAGE % "", PRICED_PAGE])
    res = await mv.amazon_with_location(AMZ, "US", "10001")
    assert res["status"] == "ok" and res["price"] == 49.99 and res["ships_to_location"] is True and res["location_used"] == "New York 10001"
    (post,) = [e for e in _FakeSession.log if e[0] == "POST"]
    assert post[2]["locationType"] == "LOCATION_INPUT" and post[2]["zipCode"] == "10001"


@pytest.mark.asyncio
async def test_other_country_uses_the_country_payload(fake_amazon):
    fake_amazon([TOKEN_PAGE % "", PRICED_PAGE])
    res = await mv.amazon_with_location(AMZ, "IN", "560001", want_html=True)
    (post,) = [e for e in _FakeSession.log if e[0] == "POST"]
    assert post[2]["locationType"] == "COUNTRY" and post[2]["countryCode"] == "IN" and "zipCode" not in post[2]
    assert res["status"] == "ok" and "html" in res


@pytest.mark.asyncio
async def test_cookie_jar_is_reused_for_the_same_marketplace_and_location(fake_amazon):
    fake_amazon([TOKEN_PAGE % "", PRICED_PAGE])
    await mv.amazon_with_location(AMZ, "IN", None)
    assert len([e for e in _FakeSession.log if e[0] == "POST"]) == 1
    fake_amazon([PRICED_PAGE])
    second = await mv.amazon_with_location(AMZ, "IN", None)
    assert second["status"] == "ok"
    assert len([e for e in _FakeSession.log if e[0] == "POST"]) == 1          # no second change within the 24 h jar
    other = mv._jar_get(("amazon.com", "GB", ""))
    assert other is None                                                      # a jar is per marketplace + location


@pytest.mark.asyncio
async def test_jar_expires_after_24_hours(fake_amazon, monkeypatch):
    fake_amazon([TOKEN_PAGE % "", PRICED_PAGE])
    await mv.amazon_with_location(AMZ, "IN", None)
    key = next(iter(mv._jars))
    stamp, jar = mv._jars[key]
    mv._jars[key] = (stamp - mv.JAR_TTL_SECONDS - 5, jar)
    assert mv._jar_get(key) is None


@pytest.mark.asyncio
async def test_a_check_page_is_reported_never_solved(fake_amazon):
    fake_amazon(['<html><body><form action="/errors/validateCaptcha">Type the characters you see in this image</form></body></html>'])
    res = await mv.amazon_with_location(AMZ, "US", "10001")
    assert res["status"] == "needs_owner_browser" and "price" not in res
    assert [e for e in _FakeSession.log if e[0] == "POST"] == []              # nothing further is sent


@pytest.mark.asyncio
async def test_two_at_a_time_gate(monkeypatch):
    mv._jars.clear()
    running = {"now": 0, "max": 0}

    class Slow(_FakeSession):
        async def get(self, url, **k):
            running["now"] += 1
            running["max"] = max(running["max"], running["now"])
            await asyncio.sleep(0.02)
            running["now"] -= 1
            return _Resp(PRICED_PAGE)
    monkeypatch.setattr(mv, "_new_session", lambda cookies=None: Slow([PRICED_PAGE], cookies))
    await asyncio.gather(*(mv.amazon_with_location(AMZ, "US", None) for _ in range(6)))
    assert running["max"] == 2 == mv.GATE_SIZE


def test_market_page_cannot_ship_is_location_not_stock():
    facts = mv.parse_amazon_market_page(CANNOT, AMZ)
    assert facts["ships_to_location"] is False and facts["ships_to_country"] is False and facts.get("in_stock") is not False


# ── location order and the probe mirror ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_probe_mirror_roundtrip_stores_postcodes_only(tmp_path):
    f = tmp_path / "probe_locations.json"
    mvs.save_probe_locations([{"label": "US East", "country": "us", "postcode": "10001", "city": "New York", "use_for": "amazon", "line1": "1 Secret St"}], f)
    saved = json.loads(f.read_text())["probe_locations"]
    assert saved == [{"label": "US East", "country": "US", "postcode": "10001", "city": "New York", "use_for": "amazon"}]
    assert mvs.load_probe_locations(f) == saved
    assert mvs.load_probe_locations(tmp_path / "missing.json") == []


PROBES = [{"label": "US East", "country": "US", "postcode": "10001", "city": "", "use_for": "amazon"},
          {"label": "UK", "country": "GB", "postcode": "EC1A1BB", "city": "", "use_for": "flipkart"}]


def test_candidates_are_default_address_then_the_owners_fallback_in_the_stores_own_country():
    got = mvs.candidate_locations("amazon.com", [("IN", "560001")], PROBES)
    assert [(c["kind"], c["country"], c["postcode"]) for c in got] == [("default_address", "IN", "560001"), ("fallback_probe", "US", "10001"), ("fallback_capital", "US", "20500")]
    assert [c["kind"] for c in mvs.candidate_locations("amazon.co.uk", [("IN", "560001")], PROBES)] == ["default_address", "fallback_capital"]       # the UK probe is for flipkart only


@pytest.mark.asyncio
async def test_default_address_that_cannot_be_shipped_to_falls_back_then_not_read():
    calls = []

    async def reader(url, country, postcode, want_html=False):
        calls.append((country, postcode))
        if country == "IN":
            return {"status": "ok", "ships_to_location": False, "country": "IN"}
        return {"status": "ok", "price": 49.99, "ships_to_location": True, "country": "US", "postal": postcode}
    res = await mvs.read_amazon_for_user(AMZ, [("IN", "560001")], PROBES, reader=reader)
    assert calls == [("IN", "560001"), ("US", "10001")]
    assert res["status"] == "ok" and res["location_kind"] == "fallback_probe" and res["ships_to_default"] is False

    async def refuse(url, country, postcode, want_html=False):
        return {"status": "ok", "ships_to_location": False}
    res = await mvs.read_amazon_for_user(AMZ, [("IN", "560001")], PROBES, reader=refuse)
    assert res["status"] == "not_read" and res["ships_to_default"] is False
    res = await mvs.read_amazon_for_user(AMZ, [], [], reader=refuse)
    assert res["status"] == "not_read"


@pytest.mark.asyncio
async def test_default_address_that_ships_is_used_first_and_a_check_page_stops_everything():
    seen = []

    async def reader(url, country, postcode, want_html=False):
        seen.append(country)
        return {"status": "ok", "price": 10.0, "ships_to_location": True}
    res = await mvs.read_amazon_for_user(AMZ, [("US", "94105")], PROBES, reader=reader)
    assert seen == ["US"] and res["location_kind"] == "default_address"

    async def captcha(url, country, postcode, want_html=False):
        seen.append("captcha")
        return {"status": "needs_owner_browser"}
    seen.clear()
    res = await mvs.read_amazon_for_user(AMZ, [("IN", "560001")], PROBES, reader=captcha)
    assert res["status"] == "needs_owner_browser" and seen == ["captcha"]


@pytest.mark.asyncio
async def test_refresh_listing_market_saves_facts_and_a_check_marker():
    listing = types.SimpleNamespace(id=1, url=AMZ, store=types.SimpleNamespace(domain="amazon.com"), market_json=None)

    async def reader(url, country, postcode, want_html=False):
        return {"status": "ok", "price": 49.99, "currency": "USD", "country": country, "postal": postcode, "ships_to_location": True, "html": "<x>"}
    assert await mvs.refresh_listing_market(listing, ["IN"], {"IN": "560001"}, reader=reader) is True
    saved = json.loads(listing.market_json)["IN"]
    assert saved["price"] == 49.99 and "html" not in saved

    async def captcha(url, country, postcode, want_html=False):
        return {"status": "needs_owner_browser", "reason": "check"}
    listing.market_json = None
    await mvs.refresh_listing_market(listing, ["IN"], {"IN": "560001"}, reader=captcha)
    assert json.loads(listing.market_json)["IN"]["status"] == "needs_owner_browser"


# ── 3. store_delivery / landed_cost ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _listing(market, url=AMZ):
    return types.SimpleNamespace(url=url, market_json=json.dumps(market), currency="USD")


def test_facts_without_a_postal_are_country_level_and_apply_to_any_postal_in_that_country():
    amazon_facts = {"price": 49.99, "delivery_cost": 3.0, "observed_at": "2099-01-01T00:00:00+00:00"}
    listing = _listing({"IN": amazon_facts})
    assert sd.facts_for(listing, "IN", "560001") == amazon_facts
    assert sd.is_fresh(listing, "IN", "560001") is True
    probe = _listing({"IN": {**amazon_facts, "postal": "10001"}})               # read for another postcode: never stands in for this address
    assert sd.facts_for(probe, "IN", "560001") is None and sd.is_fresh(probe, "IN", "560001") is False
    assert sd.facts_for(_listing({"IN": {**amazon_facts, "postal": "560001"}}), "IN", "560001") is not None


@pytest.mark.asyncio
async def test_a_non_shopify_refresh_never_overwrites_amazons_facts_with_unavailable(db_session, monkeypatch):
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.enums import CountryCode, StoreStatus, StoreTier
    store = Store(name="Other Shop", domain="othershop.example", slug="othershop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    product = Product(canonical_name="Gadget", category="General")
    db_session.add_all([store, product])
    await db_session.flush()
    facts = {"price": 49.99, "currency": "USD", "observed_at": "2020-01-01T00:00:00+00:00"}
    sp = StoreProduct(product_id=product.id, store_id=store.id, url="https://othershop.example/p/1", current_price=49.99, currency="USD", market_json=json.dumps({"IN": facts}))
    product2 = Product(canonical_name="Gadget Two", category="General")
    db_session.add(product2)
    await db_session.flush()
    plain = StoreProduct(product_id=product2.id, store_id=store.id, url="https://othershop.example/p/2", current_price=10.0, currency="USD")
    db_session.add_all([sp, plain])
    await db_session.commit()

    async def nothing(*a, **k):
        return None
    monkeypatch.setattr(sd, "read_listing_delivery", nothing)

    class _Own:                       # _refresh_listings opens its own session: hand it the test one
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, *a):
            return False
    monkeypatch.setattr("app.core.database.AsyncSessionLocal", lambda: _Own())
    assert await sd._refresh_listings([sp.id, plain.id], "IN", "560001") == 0
    await db_session.refresh(sp)
    await db_session.refresh(plain)
    kept = json.loads(sp.market_json)["IN"]
    assert kept["price"] == 49.99 and not kept.get("unavailable") and kept["delivery_checked_at"]
    assert json.loads(plain.market_json)["IN"]["unavailable"] is True           # no real facts there: the marker is still written


@pytest.mark.asyncio
async def test_landed_cost_includes_search_card_rows_labelled_unverified_and_sorts_them_last(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.enums import CountryCode, StoreStatus, StoreTier
    s1 = Store(name="Verified Shop", domain="verified.example", slug="verified", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    s2 = Store(name="Card Shop", domain="cardshop.example", slug="cardshop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    product = Product(canonical_name="Gadget", category="General")
    s3 = Store(name="Reader Shop", domain="readershop.example", slug="readershop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    db_session.add_all([s1, s2, s3, product])
    await db_session.flush()
    db_session.add_all([
        StoreProduct(product_id=product.id, store_id=s1.id, url="https://verified.example/p/1", current_price=100.0, currency="USD", shipping_cost=0.0, price_source="PAGE_DOM"),
        StoreProduct(product_id=product.id, store_id=s2.id, url="https://cardshop.example/p/1", current_price=50.0, currency="USD", shipping_cost=0.0, price_source="SEARCH_CARD"),
        StoreProduct(product_id=product.id, store_id=s3.id, url="https://readershop.example/p/2", current_price=5.0, currency="USD", shipping_cost=0.0, price_source="THIRD_PARTY_READER"),
    ])
    await db_session.commit()
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    direct = [o for o in body["options"] if o["profile"] is None and not o.get("estimated")]
    assert [(o["store_name"], o["price_unverified"]) for o in direct] == [("Verified Shop", False), ("Card Shop", True)]      # the third-party-reader row stays out
    assert "unverified" in direct[1]["note"] and direct[1]["total"] is None


@pytest.mark.asyncio
async def test_probe_location_api_validates_postcodes_and_mirrors_the_file(client, tmp_path, monkeypatch):
    monkeypatch.setattr(mvs, "PROBE_FILE", tmp_path / "probe_locations.json")
    bad = await client.post("/api/v1/probe-locations", json={"label": "US", "country": "US", "postcode": "ABC"})
    assert bad.status_code == 422
    ok = await client.post("/api/v1/probe-locations", json={"label": "US East", "country": "us", "postcode": "10001", "city": "New York"})
    assert ok.status_code == 201 and ok.json()["country"] == "US" and ok.json()["use_for"] == "amazon"
    assert json.loads((tmp_path / "probe_locations.json").read_text())["probe_locations"][0]["postcode"] == "10001"
    assert len((await client.get("/api/v1/probe-locations")).json()["probe_locations"]) == 1
    assert (await client.delete(f"/api/v1/probe-locations/{ok.json()['id']}")).status_code == 204
    assert json.loads((tmp_path / "probe_locations.json").read_text())["probe_locations"] == []


# ── 4. Flipkart ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
FLIP_URL = "https://www.flipkart.com/solaceactive-t-shirt/p/itm007f14f7e973f?pid=TSHFAKE"


def _flip_page(pincode_block=None):
    product = {"productInfo": {"value": {"itemId": "ITM007F14F7E973F", "titles": {"title": "SOLACEACTIVE T-Shirt"},
                                         "pricing": {"finalPrice": {"value": 299}, "mrp": {"value": 1499}},
                                         "rating": {"average": 4.3, "count": 1500, "reviewCount": 210}}}}
    state = {"pageDataV4": {"page": {"data": {"10003": [{"widget": {"data": {"products": [product]}}}]}}}}
    if pincode_block:
        state["serviceability"] = pincode_block
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(state)};</script></html>"


class _S:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _resolve_flipkart(monkeypatch, page, pin="560034"):
    fetched = []

    async def get(session, url, **k):
        fetched.append(url)
        return _Resp(page)

    async def locs():
        return [("IN", pin)] if pin else []
    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _S())
    monkeypatch.setattr(ear, "get_with_retry", get)
    monkeypatch.setattr(mvs, "scrape_default_locations", locs)
    return fetched, asyncio.run(ear.EnterpriseApiResolvers().resolve_flipkart(FLIP_URL))


def test_flipkart_reads_the_product_page_first_with_ratings_and_marks_pin_as_needing_the_owner_browser(monkeypatch):
    fetched, d = _resolve_flipkart(monkeypatch, _flip_page())
    assert fetched == ["https://www.flipkart.com/solaceactive-t-shirt/p/itm007f14f7e973f?pid=TSHFAKE"]       # the product page, not the search page
    assert d.price == 299.0 and d.rating == 4.3 and d.review_count == 210 and d.price_source == "PAGE_STRUCTURED"
    assert d.ships_to_location is None and "needs owner browser" in d.shipping_note


def test_flipkart_records_serviceability_only_when_the_page_states_it_for_that_pin(monkeypatch):
    _, d = _resolve_flipkart(monkeypatch, _flip_page({"pincode": "560034", "serviceable": False}))
    assert d.ships_to_location is False and d.location_used == "PIN 560034"
    _, other = _resolve_flipkart(monkeypatch, _flip_page({"pincode": "110001", "serviceable": False}))
    assert other.ships_to_location is None


def test_flipkart_falls_back_to_search_only_when_the_product_page_has_nothing(monkeypatch):
    pages = {"n": 0}

    async def get(session, url, **k):
        pages["n"] += 1
        return _Resp("<html></html>" if "/search" not in url else _flip_page())

    async def locs():
        return []
    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _S())
    monkeypatch.setattr(ear, "get_with_retry", get)
    monkeypatch.setattr(mvs, "scrape_default_locations", locs)
    d = asyncio.run(ear.EnterpriseApiResolvers().resolve_flipkart(FLIP_URL))
    assert pages["n"] == 2 and d.price == 299.0 and d.price_source is None          # a search card: try_resolve labels it SEARCH_CARD


# ── 5. ratings ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_walmart_rating_fields_from_both_shapes():
    assert ear.walmart_rating_fields({"averageRating": 4.6, "numberOfReviews": 1234}, {}) == (4.6, 1234)
    assert ear.walmart_rating_fields({}, {"reviews": {"roundedAverageOverallRating": 4.1, "totalReviewCount": 87}}) == (4.1, 87)
    assert ear.walmart_rating_fields({}, {}) == (None, None)
    assert ear.walmart_rating_fields({"averageRating": 9, "numberOfReviews": -3}, {}) == (None, None)       # not a star rating / count: not stored


def test_resolve_walmart_carries_rating_and_review_count(monkeypatch):
    state = {"props": {"pageProps": {"initialData": {"data": {"product": {
        "name": "Acme Widget Pro Speaker", "priceInfo": {"currentPrice": {"price": 49.99}}, "availabilityStatus": "IN_STOCK",
        "averageRating": 4.5, "numberOfReviews": 321}}}}}}
    page = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script></html>'

    async def get(session, url, **k):
        return _Resp(page)
    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _S())
    monkeypatch.setattr(ear, "get_with_retry", get)
    d = asyncio.run(ear.EnterpriseApiResolvers().resolve_walmart("https://www.walmart.com/ip/Acme-Widget-Pro-Speaker/123456"))
    assert d.price == 49.99 and d.rating == 4.5 and d.review_count == 321


RATED = """<html><head><title>Rated Gadget</title><script type="application/ld+json">{"@type":"Product","name":"Rated Gadget Deluxe","sku":"RG1",
"aggregateRating":{"@type":"AggregateRating","ratingValue":"4.4","reviewCount":"58"},
"offers":{"@type":"Offer","price":"20.00","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head>
<body><h1>Rated Gadget Deluxe</h1><button>Add to cart</button></body></html>"""
RATED_AMAZON = """<html><head><script type="application/ld+json">{"@type":"Product","name":"Rated Speaker Mini","sku":"RS1","offers":{"@type":"Offer","price":"19.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head><body><span id="productTitle">Rated Speaker Mini</span><span id="acrPopover" title="4.2 out of 5 stars"><span class="a-icon-alt">4.2 out of 5 stars</span></span>
<span id="acrCustomerReviewText">1,234 ratings</span><div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">$19.99</span></span></div>
<input id="add-to-cart-button" type="submit"></body></html>"""


def test_ratings_from_html_reads_markup_and_amazon_widgets():
    from app.api.extension import ratings_from_html
    assert ratings_from_html(RATED) == (4.4, 58)
    assert ratings_from_html(RATED_AMAZON) == (4.2, 1234)
    assert ratings_from_html("<html><body>nothing</body></html>") == (None, None)


@pytest.mark.asyncio
async def test_extension_ingest_stores_rating_and_review_count(client, db_session):
    from app.models.store_product import StoreProduct
    body = (await client.post("/api/v1/extension/ingest", json={"url": "https://www.example-store.com/products/rated-gadget", "html": RATED})).json()
    assert body["success"] is True and body["rating"] == 4.4 and body["review_count"] == 58
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    assert (listing.rating, listing.review_count) == (4.4, 58)
    amz = (await client.post("/api/v1/extension/ingest", json={"url": "https://www.amazon.com/dp/B0FAKERATE", "html": RATED_AMAZON})).json()
    assert amz["success"] is True and amz["rating"] == 4.2 and amz["review_count"] == 1234
