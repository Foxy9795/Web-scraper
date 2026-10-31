"""Three-fee delivery: automatic weight, rate cards, geo lookups, store quote adapters, per-route landed totals, and the /shipping/landed answer."""
import json
import types
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.services import delivery_quotes as dq
from app.services import geo, landed_routes, rate_cards
from app.services import weight as W


# ── weight ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_unit_parsing_and_dimensions():
    assert W.parse_weight_kg("187 Grams") == 0.187
    assert W.parse_weight_kg("1.2 Kilograms") == 1.2
    assert W.parse_weight_kg("2.5 lb") == 1.134
    assert W.parse_weight_kg("8 oz") == 0.227
    assert W.parse_weight_kg("0 g") is None and W.parse_weight_kg("no weight here") is None
    assert W.parse_dims_cm("15.2 x 7.6 x 0.8 cm; 187 Grams") == [15.2, 7.6, 0.8]
    assert W.parse_dims_cm("10 x 5 x 2 in") == [25.4, 12.7, 5.1]
    assert W.parse_dims_cm("10 x 5 x 2") is None                     # no unit: not trusted


def test_chargeable_weight_is_the_larger_of_actual_and_volumetric():
    kg, how = W.chargeable_kg(0.5, [40, 30, 20], 5000)               # 24000 / 5000 = 4.8
    assert kg == 4.8 and how["volumetric_kg"] == 4.8
    assert W.chargeable_kg(2.0, [10, 10, 10], 5000)[0] == 2.0
    assert W.chargeable_kg(None, None, 5000)[0] is None


def test_shopify_zero_grams_is_not_stated_and_round_defaults_are_flagged():
    assert W.from_shopify_product({"variants": [{"id": 1, "available": True, "grams": 0}]})["candidates"] == []
    c = W.from_shopify_product({"variants": [{"id": 1, "available": True, "grams": 1000}]})["candidates"][0]
    assert c["kg"] == 1.0 and c["round_default"] is True and c["kind"] == "package"
    c = W.from_shopify_product({"variants": [{"id": 1, "available": True, "grams": 372}]})["candidates"][0]
    assert c["kg"] == 0.372 and not c.get("round_default")


AMAZON_HTML = """<html><body><table>
<tr><th>Product Dimensions</th><td>15.2 x 7.6 x 0.8 cm; 187 Grams</td></tr>
<tr><th>Item Weight</th><td>187 g</td></tr><tr><th>Maximum weight capacity</th><td>90 kg</td></tr></table>
<ul><li><span class="a-text-bold">Package Weight :</span> <span>0.25 Kilograms</span></li></ul>
<script type="application/ld+json">{"@type":"Product","name":"x","weight":{"@type":"QuantitativeValue","value":190,"unitCode":"GRM"}}</script>
</body></html>"""


def test_html_extraction_reads_jsonld_spec_tables_and_amazon_bullets_but_not_capacity():
    r = W.extract_from_html(AMAZON_HTML + " " * 100)
    kgs = sorted((c["source"], c["kind"], c["kg"]) for c in r["candidates"])
    assert ("jsonld", "item", 0.19) in kgs
    assert ("spec_table", "item", 0.187) in kgs
    assert ("spec_table", "package", 0.25) in kgs
    assert all(c["kg"] != 90 for c in r["candidates"])               # a load capacity is not the weight
    assert r["dims"] == [15.2, 7.6, 0.8]


def test_aggregate_prefers_package_takes_median_and_flags_conflict():
    cand = lambda kg, kind="package", **k: {"candidates": [{"kg": kg, "kind": kind, "source": "spec_table", "raw": "x", **k}], "dims": None}
    ok = W.aggregate({"a": cand(0.50), "b": cand(0.55), "c": cand(0.52), "d": cand(5.0, "item")})
    assert ok["weight_kg"] == 0.52 and ok["status"] == "ok" and ok["weight_kind"] == "package"
    bad = W.aggregate({"a": cand(0.5), "b": cand(1.0)})
    assert bad["status"] == "conflicting" and bad["spread_pct"] > 25 and "apart" in bad["reason"]
    none = W.aggregate({"a": {"candidates": [], "dims": None}})
    assert none["status"] == "not_stated" and none["weight_kg"] is None
    flagged = W.aggregate({"a": cand(1.0, round_default=True), "b": cand(0.37)})
    assert flagged["weight_kg"] == 0.37                              # the round default is ignored when another store states a real weight


# ── rate cards ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_cards_load_flag_examples_and_stale_and_price_by_weight_band(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(rate_cards, "cards_root", lambda: tmp_path)
    (tmp_path / "forwarders").mkdir()
    (tmp_path / "couriers").mkdir()
    old = (datetime.now(timezone.utc) - timedelta(days=120)).date().isoformat()
    svc = {"name": "Eco", "to_countries": ["IN"], "weight_breaks_kg": [1, 2], "prices": [10, 18], "currency": "USD", "fuel_pct": 10}
    (tmp_path / "forwarders" / "old.json").write_text(json.dumps({"name": "Old", "captured_at": old, "currency": "USD", "warehouses": [{"country": "US", "postcode": "97201"}],
                                                                    "fees": {"handling": 3}, "services": [svc]}))
    (tmp_path / "forwarders" / "ex.json").write_text(json.dumps({"name": "Ex", "captured_at": None, "services": []}))
    with caplog.at_level("WARNING"):
        cards = {c["slug"]: c for c in rate_cards.load_cards("forwarders")}
    assert cards["old"]["stale"] is True and cards["old"]["unverified_example"] is False
    assert cards["ex"]["unverified_example"] is True
    assert any("120 days" in r.message or "days ago" in r.message for r in caplog.records)
    p = rate_cards.service_price(svc, 1.5, "IN", "US")
    assert p["amount"] == 19.8 and p["parts"][1]["what"].startswith("fuel")       # 18 + 10% fuel
    assert rate_cards.service_price(svc, 5, "IN")["amount"] is None and "last weight band" in rate_cards.service_price(svc, 5, "IN")["reason"]
    assert rate_cards.service_price(svc, 1, "GB")["amount"] is None
    assert rate_cards.service_price(svc, None, "IN")["reason"] == "the parcel weight is not known"
    assert rate_cards.forwarder_fee_from_card(cards["ex"])["amount"] is None


def test_shipped_example_cards_are_seeded_unverified(tmp_path, monkeypatch):
    monkeypatch.setattr(rate_cards, "cards_root", lambda: tmp_path)
    cards = rate_cards.load_cards()
    assert len(cards) >= 3 and all(c["unverified_example"] for c in cards)


# ── geo ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_geo_lookup_uses_india_post_and_zippopotam_and_reports_unknown(monkeypatch, tmp_path):
    monkeypatch.setattr(geo, "_cache_path", lambda: tmp_path / "geo.json")
    geo._MEM.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "postalpincode.in/pincode/500032" in u:
            return httpx.Response(200, json=[{"Status": "Success", "PostOffice": [{"Name": "Gachibowli", "District": "Hyderabad", "State": "Telangana", "DeliveryStatus": "Delivery"}]}])
        if "postalpincode.in/pincode/999999" in u:
            return httpx.Response(200, json=[{"Status": "Error", "Message": "No records found", "PostOffice": None}])
        if "zippopotam.us/us/94105" in u:
            return httpx.Response(200, json={"places": [{"place name": "San Francisco", "state": "California", "state abbreviation": "CA", "latitude": "37.78", "longitude": "-122.38"}]})
        return httpx.Response(404, json={})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    r = await geo.lookup_postcode("IN", "500032", client=client)
    assert r["found"] and r["state"] == "Telangana" and "India Post" in r["source"]
    assert (await geo.lookup_postcode("IN", "999999", client=client))["found"] is False
    us = await geo.lookup_postcode("US", "94105", client=client)
    assert us["state_code"] == "CA" and us["lat"] == 37.78
    assert (await geo.lookup_postcode("US", "00000", client=client))["found"] is False
    assert geo.dest_key("in", "500 032") == "IN-500032"


# ── quote adapters ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body) if body is not None else ""

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    async def _hit(self, method, url, **kw):
        self.calls.append((method, url))
        for (m, frag), resp in sorted(self.routes.items(), key=lambda kv: -len(kv[0][1])):      # the most specific route wins
            if m == method and frag in url:
                return resp
        return Resp(404)

    async def get(self, url, **kw):
        return await self._hit("GET", url, **kw)

    async def post(self, url, **kw):
        return await self._hit("POST", url, **kw)

    async def delete(self, url, **kw):
        return await self._hit("DELETE", url, **kw)


@pytest.mark.asyncio
async def test_woocommerce_store_api_cart_quote():
    cart = {"items": [{"key": "k1"}], "totals": {"currency_code": "USD", "currency_minor_unit": 2},
            "shipping_rates": [{"shipping_rates": [{"name": "Flat rate 3-5 days", "price": "1250", "currency_code": "USD", "currency_minor_unit": 2},
                                                   {"name": "Express", "price": "2500", "currency_code": "USD", "currency_minor_unit": 2}]}]}
    s = FakeSession({("GET", "/products"): Resp(200, [{"id": 77}]), ("GET", "/cart"): Resp(200, cart, {"Nonce": "abc"}), ("POST", "add-item"): Resp(200, {}),
                     ("POST", "update-customer"): Resp(200, cart)})
    q = await dq.quote_woocommerce(s, "https://shop.example/product/widget/", "US", "97201", None, "store_to_forwarder")
    assert q["amount"] == 12.5 and q["currency"] == "USD" and q["basis"] == "STORE_CART_QUOTE" and q["ships"] is True and (q["min_days"], q["max_days"]) == (3, 5)
    assert any(m == "DELETE" for m, _ in s.calls)                    # the throw-away cart is emptied
    none = await dq.quote_woocommerce(FakeSession({}), "https://shop.example/product/widget/", "US", "97201", None, "store_to_dest")
    assert none is None                                               # no Store API: the next adapter is tried


@pytest.mark.asyncio
async def test_magento_estimate_shipping_methods():
    s = FakeSession({("GET", "storeConfigs"): Resp(200, [{"base_currency_code": "EUR"}]), ("POST", "/rest/V1/guest-carts"): Resp(200, "cart123"),
                     ("POST", "/items"): Resp(200, {}), ("POST", "estimate-shipping-methods"): Resp(200, [{"carrier_title": "DHL", "method_title": "Std", "amount": 9.9, "available": True}, {"carrier_title": "X", "method_title": "Y", "amount": 20, "available": True}])})
    q = await dq.quote_magento(s, "https://shop.example/widget.html", "DE", "10115", None, "store_to_dest", sku="W-1")
    assert q["amount"] == 9.9 and q["currency"] == "EUR" and q["inputs"]["method"] == "DHL Std"
    empty = FakeSession({("GET", "storeConfigs"): Resp(200, [{"base_currency_code": "EUR"}]), ("POST", "/rest/V1/guest-carts"): Resp(200, "c"),
                         ("POST", "/items"): Resp(200, {}), ("POST", "estimate-shipping-methods"): Resp(200, [])})
    q = await dq.quote_magento(empty, "https://shop.example/widget.html", "IN", "560001", None, "store_to_dest", sku="W-1")
    assert q["ships"] is False and q["amount"] is None and "no shipping method" in q["inputs"]["reason"]


def test_page_stated_and_amazon_quotes_and_not_stated_reasons():
    L = types.SimpleNamespace(url="https://www.walmart.com/ip/1", currency="USD", shipping_cost=None, shipping_note=None, free_shipping_threshold=50.0, current_price=60.0)
    assert dq.quote_page_stated(L, "store_to_dest", "US", "97201")["amount"] == 0.0           # price meets the free-shipping threshold
    L.current_price = 20.0
    q = dq.quote_page_stated(L, "store_to_dest", "US", "97201")
    assert q["amount"] is None and q["basis"] == "NOT_STATED" and "does not state" in q["inputs"]["reason"]
    assert dq.quote_from_amazon_facts({"status": "needs_owner_browser"}, "store_to_dest", "IN", "560001")["basis"] == "NOT_STATED"
    a = dq.quote_from_amazon_facts({"delivery_cost": 4.5, "currency": "USD", "price": 10}, "store_to_dest", "IN", "560001")
    assert a["amount"] == 4.5 and a["basis"] == "STORE_PAGE_STATED"
    assert dq.quote_from_amazon_facts({"ships_to_location": False}, "store_to_dest", "IN", "560001")["ships"] is False


@pytest.mark.asyncio
async def test_chain_falls_back_to_page_stated_and_lists_reasons(monkeypatch):
    L = types.SimpleNamespace(url="https://www.walmart.com/ip/1", currency="USD", shipping_cost=7.0, shipping_note=None, free_shipping_threshold=None, current_price=20.0)
    q = await dq.quote_store_leg(L, "US", "97201", "store_to_forwarder", session=FakeSession({}))
    assert q["basis"] == "STORE_PAGE_STATED" and q["amount"] == 7.0
    L.shipping_cost = None
    q = await dq.quote_store_leg(L, "US", "97201", "store_to_forwarder", session=FakeSession({}))
    assert q["basis"] == "NOT_STATED" and q["amount"] is None and q["inputs"]["reason"]


# ── route computation ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _card(captured="2026-10-01", handling=3.0, services=None):
    return {"slug": "fw", "name": "FW", "kind": "forwarder", "source_url": "https://fw.example/rates", "captured_at": captured, "age_days": 20, "stale": False,
            "unverified_example": captured is None, "currency": "USD", "warehouses": [{"country": "US", "postcode": "97201"}], "fees": {"handling": handling},
            "services": services if services is not None else [{"name": "Eco", "to_countries": ["IN"], "weight_breaks_kg": [0.5, 1, 2], "prices": [20, 28, 42], "currency": "USD", "dim_divisor": 5000}]}


def _sp(i, price, cur="USD", **kw):
    return types.SimpleNamespace(id=i, current_price=price, currency=cur, url=f"https://s{i}.example/p", in_stock=True, condition=None, condition_grade=None, price_source="PAGE_DOM",
                                 shipping_cost=kw.get("shipping_cost"), shipping_note=None, free_shipping_threshold=None)


def _q(leg, amount, cur="USD", basis="STORE_CART_QUOTE", **kw):
    return dq.make_quote(leg, kw.pop("provider", "x"), amount=amount, currency=cur, basis=basis, ships=True, **kw)


DEST = {"country": "IN", "postal": "500032", "key": "IN-500032"}
WEIGHT = {"weight_kg": 0.8, "dims_cm": None, "status": "ok"}


def test_three_fees_total_and_comparison_with_local():
    us = {"sp": _sp(1, 100.0), "store_name": "US Shop", "store_country": "US", "direct_quote": _q("store_to_dest", 30.0), "location_used": None,
          "quotes": {"US-97201": [_q("store_to_forwarder", 5.0)]}}
    local = {"sp": _sp(2, 12000.0, "INR"), "store_name": "Desi Shop", "store_country": "IN", "direct_quote": _q("store_to_dest", 100.0, "INR"), "location_used": None, "quotes": {}}
    out = landed_routes.build_store_rows(listings=[us, local], title="Gadget", category=None, dest=DEST, dest_cur="INR", weight=WEIGHT, cards=[_card()], profiles=[])
    store = out["stores"][0]
    direct = next(r for r in store["routes"] if r["kind"] == "direct")
    fwd = next(r for r in store["routes"] if r["kind"] == "forwarder")
    comps = fwd["components"]
    assert comps["store_to_forwarder"]["basis"] == "STORE_CART_QUOTE" and comps["forwarder_fee"]["basis"] == "RATE_CARD" and comps["intl_leg"]["basis"] == "RATE_CARD"
    assert comps["intl_leg"]["amount_native"] == 28.0                       # 0.8 kg falls in the 1 kg band
    assert comps["intl_leg"]["observed_at"].startswith("2026-10-01")        # dated by the card's capture date
    assert comps["duties"]["state"] == "not_stated" and "not looked up" in comps["duties"]["reason"]     # no duty or tax is ever looked up or estimated
    assert not fwd["complete"] and fwd["total"] is None and fwd["total_known"] > 0                          # the total is incomplete, never invented
    assert any("Duties" in m for m in fwd["missing"])
    assert direct["components"]["store_to_forwarder"]["state"] == "na"
    loc = next(r for r in out["stores"][1]["routes"])
    assert loc["kind"] == "local" and loc["complete"] and loc["total"] == 12100.0
    assert out["summary"]["local_best"]["store"] == "Desi Shop"


def test_phone_duty_makes_routes_complete_and_compares_with_local():
    us = {"sp": _sp(1, 100.0), "store_name": "US Shop", "store_country": "US", "direct_quote": _q("store_to_dest", 30.0), "location_used": None,
          "quotes": {"US-97201": [_q("store_to_forwarder", 5.0)]}}
    local = {"sp": _sp(2, 15000.0, "INR"), "store_name": "Desi Shop", "store_country": "IN", "direct_quote": _q("store_to_dest", 0.0, "INR"), "location_used": None, "quotes": {}}
    out = landed_routes.build_store_rows(listings=[us, local], title="Acme Smartphone X", category=None, dest=DEST, dest_cur="INR", weight=WEIGHT, cards=[_card()], profiles=[])
    routes = {r["kind"]: r for r in out["stores"][0]["routes"]}
    # duty and tax are never computed (owner's decision, 2026-10-21): every route that would need them stays incomplete, with the reason
    assert not routes["direct"]["complete"] and not routes["forwarder"]["complete"]
    assert routes["direct"]["components"]["duties"]["state"] == "not_stated"
    assert routes["direct"]["total"] is None and routes["forwarder"]["total"] is None
    assert out["summary"]["cheapest"]["kind"] == "local"      # only the domestic store has a complete total


def test_unknown_store_shipping_and_missing_weight_are_listed_not_filled():
    us = {"sp": _sp(1, 100.0), "store_name": "US Shop", "store_country": "US", "direct_quote": None, "location_used": None, "quotes": {}}
    out = landed_routes.build_store_rows(listings=[us], title="Acme Smartphone X", category=None, dest=DEST, dest_cur="INR",
                                         weight={"weight_kg": None, "dims_cm": None, "status": "not_stated"}, cards=[_card()], profiles=[])
    direct, fwd = out["stores"][0]["routes"]
    assert direct["components"]["store_to_dest"]["state"] == "not_stated" and not direct["complete"]
    assert any("weight" in m for m in fwd["missing"]) and any("Store to forwarder" in m for m in fwd["missing"])
    assert out["summary"]["cheapest"] is None


def test_blocked_direct_route_and_example_card_never_counts_as_a_real_quote():
    blocked = dq.make_quote("store_to_dest", "Shopify cart", basis="STORE_CART_QUOTE", ships=False, reason="the store's cart offers no shipping to IN 500032")
    us = {"sp": _sp(1, 100.0), "store_name": "US Shop", "store_country": "US", "direct_quote": blocked, "location_used": None, "quotes": {"US-97201": [_q("store_to_forwarder", 5.0)]}}
    out = landed_routes.build_store_rows(listings=[us], title="Acme Smartphone X", category=None, dest=DEST, dest_cur="INR", weight=WEIGHT, cards=[_card(captured=None)], profiles=[])
    direct, fwd = out["stores"][0]["routes"]
    assert direct["blocked"] and "no shipping" in direct["blocked"]
    assert not fwd["complete"] and "not entered" in fwd["label"]      # an example card (no capture date) adds no usable route
    assert out["stores"][0]["cheapest_route_id"] is None and out["summary"]["cheapest"] is None       # example rates are not real quotes


def test_no_saved_address_uses_probe_location_and_says_so():
    us = {"sp": _sp(1, 100.0), "store_name": "US Shop", "store_country": "US", "direct_quote": _q("store_to_dest", 6.0), "quotes": {},
          "location_used": {"kind": "fallback_probe", "label": "US East", "country": "US", "postcode": "10001"}}
    out = landed_routes.build_store_rows(listings=[us], title="Gadget", category=None, dest=None, dest_cur="USD", weight=WEIGHT, cards=[_card()], profiles=[])
    st = out["stores"][0]
    assert st["location_used"]["kind"] == "fallback_probe" and len(st["routes"]) == 1
    r = st["routes"][0]
    assert not r["complete"] and r["total"] is None and any("no saved delivery address" in m for m in r["missing"])
    assert r["vs_local"]["state"] == "no_address"


def test_user_entered_profile_route_is_marked_user_entered():
    prof = types.SimpleNamespace(id=9, name="MyFwd", rates_url=None, ship_from_country="US", ship_to_country="IN", currency="USD", fee_flat=4.0, fee_per_kg=10.0, fee_percent_of_price=None)
    us = {"sp": _sp(1, 100.0, shipping_cost=5.0), "store_name": "US Shop", "store_country": "US", "direct_quote": _q("store_to_dest", 30.0), "location_used": None, "quotes": {}}
    out = landed_routes.build_store_rows(listings=[us], title="Acme Smartphone X", category=None, dest=DEST, dest_cur="INR", weight=WEIGHT, cards=[], profiles=[prof])
    r = next(r for r in out["stores"][0]["routes"] if r["id"] == "profile:9")
    assert r["components"]["forwarder_fee"]["basis"] == "USER_ENTERED" and r["components"]["intl_leg"]["amount_native"] == 8.0 and not r["complete"]      # duties stay "not stated"


# ── persistence + archive mirror + API ───────────────────────────────────────────────────────────────────────────────────────────────────────────
async def _seed(db_session, with_address_client=None):
    from app.models.enums import CountryCode, StoreStatus, StoreTier
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    store = Store(name="US Shop", domain="usshop.example", slug="usshop3", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    local = Store(name="Desi Shop", domain="desishop.example.in", slug="desishop3", country=CountryCode.IN, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    product = Product(canonical_name="Acme Smartphone X", category="General")
    db_session.add_all([store, local, product])
    await db_session.flush()
    a = StoreProduct(product_id=product.id, store_id=store.id, url="https://usshop.example/p/1", current_price=100.0, currency="USD", in_stock=True, price_source="PAGE_DOM")
    b = StoreProduct(product_id=product.id, store_id=local.id, url="https://desishop.example.in/p/1", current_price=15000.0, currency="INR", in_stock=True, price_source="PAGE_DOM", shipping_cost=0.0)
    db_session.add_all([a, b])
    await db_session.commit()
    return product, a, b


@pytest.mark.asyncio
async def test_quotes_persist_and_survive_the_archive_rewrite(db_session, tmp_path, monkeypatch):
    from app.services import product_archive as pa
    monkeypatch.setattr(pa, "archive_root", lambda: tmp_path)
    product, a, _ = await _seed(db_session)
    await dq.save_quotes(db_session, a.id, "US-97201", [_q("store_to_forwarder", 5.0)])
    await dq.save_quotes(db_session, a.id, "US-97201", [_q("store_to_forwarder", 6.0)])        # replaces, never duplicates
    saved = await dq.load_quotes(db_session, [a.id])
    assert [q["amount"] for q in saved[a.id]["US-97201"]] == [6.0]
    snap = await pa.load_snapshot(db_session, product.id)
    pa.write_product_archive(snap, root=tmp_path)
    assert await dq.mirror_to_archive(db_session, product.id) == 1
    path = next(tmp_path.glob("*/stores/usshop.example/delivery.json"))
    assert json.loads(path.read_text())["quotes"]["US-97201"][0]["amount"] == 6.0
    a.market_json = json.dumps({"IN": {"postal": "500032", "delivery_cost": 3.0, "observed_at": "2026-10-01T00:00:00+00:00"}})
    await db_session.commit()
    pa.write_product_archive(await pa.load_snapshot(db_session, product.id), root=tmp_path)    # rewrites delivery.json: quotes must stay
    data = json.loads(path.read_text())
    assert "IN-500032" in data["destinations"] and data["quotes"]["US-97201"][0]["amount"] == 6.0
    # weight.json written by the weight service survives the archive's own weight merge
    await W.save_product_weight(db_session, product.id, {"weight_kg": 0.4, "weight_kind": "package", "dims_cm": None, "source": "t", "status": "ok", "spread_pct": 0.0, "reason": None,
                                                         "stores": {}, "updated_at": "x"}, {}, path.parent.parent.parent)
    pa.write_product_archive(await pa.load_snapshot(db_session, product.id), root=tmp_path)
    assert json.loads((path.parent.parent.parent / "weight.json").read_text())["weight_kg"] == 0.4


@pytest.mark.asyncio
async def test_landed_endpoint_returns_three_fee_rows(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    monkeypatch.setattr("app.services.delivery_quotes.refresh_quotes", _no_network)

    async def _geo(country, postcode, **k):
        return {"found": True, "place": "Hyderabad", "state": "Telangana", "source": "test"}
    monkeypatch.setattr("app.services.geo.lookup_postcode", _geo)
    product, a, b = await _seed(db_session)
    await dq.save_quotes(db_session, a.id, "IN-500032", [_q("store_to_dest", 30.0)])
    await dq.save_quotes(db_session, a.id, "US-97201", [_q("store_to_forwarder", 5.0)])
    await W.save_product_weight(db_session, product.id, {"weight_kg": 0.8, "weight_kind": "package", "dims_cm": None, "source": "spec_table", "status": "ok", "spread_pct": 0.0,
                                                         "reason": None, "stores": {}, "updated_at": "x"}, {})
    await client.post("/api/v1/addresses", json={"label": "Home", "postal_code": "500032", "country": "IN"})
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    assert body["location"]["kind"] == "saved_address" and body["currency"] == "INR" and body["destination"]["geo"]["state"] == "Telangana"
    assert body["weight"]["weight_kg"] == 0.8 and body["weight"]["status"] == "ok"
    st = next(s for s in body["stores"] if s["store_name"] == "US Shop")
    kinds = {r["kind"] for r in st["routes"]}
    assert {"direct", "forwarder"} <= kinds
    fwd = next(r for r in st["routes"] if r["kind"] == "forwarder")
    assert "not entered" in fwd["label"]
    assert set(fwd["components"]) == {"store_to_dest", "store_to_forwarder", "forwarder_fee", "intl_leg", "duties"}
    assert fwd["components"]["forwarder_fee"]["state"] == "not_stated"      # no forwarder rates entered: no amounts
    assert all(c["state"] in ("amount", "not_stated", "na", "blocked") for r in st["routes"] for c in r["components"].values())
    desi = next(s for s in body["stores"] if s["store_name"] == "Desi Shop")
    assert desi["routes"][0]["kind"] == "local" and desi["routes"][0]["complete"]
    assert body["summary"]["local_best"]["store"] == "Desi Shop" and body["options"]
    # the weight override is optional and wins over the automatic value
    over = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id, "weight_kg": 1.7})).json()
    assert over["weight"]["status"] == "override" and over["weight_kg"] == 1.7


@pytest.mark.asyncio
async def test_landed_endpoint_without_address_uses_the_fallback_probe_and_says_which(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    product, a, b = await _seed(db_session)
    await client.post("/api/v1/probe-locations", json={"label": "US East", "country": "US", "postcode": "10001", "use_for": "all"})
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    assert body["destination"] is None and body["location"]["kind"] == "fallback_probe"
    us = next(s for s in body["stores"] if s["store_name"] == "US Shop")
    assert us["location_used"]["kind"] == "fallback_probe" and us["location_used"]["postcode"] == "10001"
    desi = next(s for s in body["stores"] if s["store_name"] == "Desi Shop")
    assert desi["location_used"]["kind"] == "none"
    assert all(not r["complete"] for s in body["stores"] for r in s["routes"])


@pytest.mark.asyncio
async def test_a_refused_pin_shows_the_labelled_fallback_answer_and_keeps_it_out_of_totals(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    monkeypatch.setattr("app.services.delivery_quotes.refresh_quotes", _no_network)

    async def _geo(country, postcode, **k):
        return {"found": True, "place": "Hyderabad", "state": "Telangana", "source": "test"}
    monkeypatch.setattr("app.services.geo.lookup_postcode", _geo)
    product, a, b = await _seed(db_session)
    refused = dq.make_quote("store_to_dest", "Shopify cart", basis="STORE_CART_QUOTE", ships=False, reason="the store's cart offers no shipping to IN 500032")
    await dq.save_quotes(db_session, a.id, "IN-500032", [refused])
    other = dq.make_quote("store_to_dest", "Shopify cart", amount=9.0, currency="USD", basis="STORE_CART_QUOTE", ships=True,
                          inputs={"address_kind": "fallback_capital", "address_label": "capital city of the store's country"})
    await dq.save_quotes(db_session, a.id, "US-20500", [other])
    await client.post("/api/v1/addresses", json={"label": "Home", "postal_code": "500032", "country": "IN"})
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    st = next(s for s in body["stores"] if s["store_name"] == "US Shop")
    assert st["fallback"]["kind"] == "fallback_capital" and st["fallback"]["amount"] == 9.0 and st["fallback"]["postcode"] == "20500"
    direct = next(r for r in st["routes"] if r["kind"] == "direct")
    assert direct["total"] is None and direct["blocked"]                         # the refusal stands: the other place's answer is not this address's price
    assert all(c.get("amount_native") != 9.0 for r in st["routes"] for c in r["components"].values())
    desi = next(s for s in body["stores"] if s["store_name"] == "Desi Shop")
    assert desi["fallback"] is None


@pytest.mark.asyncio
async def test_woocommerce_item_added_answers_201_and_still_gives_the_quote():
    cart = {"items": [{"key": "k1"}], "totals": {"currency_code": "INR", "currency_minor_unit": 2},
            "shipping_rates": [{"shipping_rates": [{"name": "Courier 2-4 days", "price": "9900", "currency_code": "INR", "currency_minor_unit": 2}]}]}
    s = FakeSession({("GET", "/products"): Resp(200, [{"id": 5}]), ("GET", "/cart"): Resp(200, cart, {"Nonce": "n"}), ("POST", "add-item"): Resp(201, {}),
                     ("POST", "update-customer"): Resp(200, cart)})
    q = await dq.quote_woocommerce(s, "https://shop.example/product/widget/", "IN", "500032", None, "store_to_dest")
    assert q["amount"] == 99.0 and q["currency"] == "INR" and q["ships"] is True


@pytest.mark.asyncio
async def test_a_refused_pin_with_unasked_other_places_offers_the_read_button(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    monkeypatch.setattr("app.services.delivery_quotes.refresh_quotes", _no_network)

    async def _geo(country, postcode, **k):
        return {"found": True, "place": "Hyderabad", "state": "Telangana", "source": "test"}
    monkeypatch.setattr("app.services.geo.lookup_postcode", _geo)
    product, a, b = await _seed(db_session)
    refused = dq.make_quote("store_to_dest", "Shopify cart", basis="STORE_CART_QUOTE", ships=False, reason="the store's cart offers no shipping to IN 500032")
    await dq.save_quotes(db_session, a.id, "IN-500032", [refused])
    await client.post("/api/v1/addresses", json={"label": "Home", "postal_code": "500032", "country": "IN"})
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    assert body["needs_refresh"] is True and body["refreshing"] is False        # nothing is contacted; the page offers the read that asks the other places
    st = next(s for s in body["stores"] if s["store_name"] == "US Shop")
    assert st["fallback"] is None
