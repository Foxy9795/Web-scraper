"""Saved addresses (many per user, validated postal codes), user-entered shipping profiles and the landed-cost options built only from stated figures + those entries."""
import pytest
from sqlalchemy import select

from app.scraper.offer_details import details_from_jsonld_offer

HOME = {"label": "Home", "recipient": "A. Person", "line1": "12 MG Road", "city": "Bengaluru", "state": "KA", "postal_code": "560001", "country": "IN"}


@pytest.mark.asyncio
async def test_many_addresses_one_default_and_postal_codes_are_validated(client):
    first = (await client.post("/api/v1/addresses", json=HOME)).json()
    assert first["is_default"] is True and first["postal_code"] == "560001"
    office = (await client.post("/api/v1/addresses", json={**HOME, "label": "Office", "postal_code": "110001"})).json()
    assert office["is_default"] is False
    bad = await client.post("/api/v1/addresses", json={**HOME, "label": "Typo", "postal_code": "5600"})
    assert bad.status_code == 422 and "IN" in bad.json()["detail"]
    us = await client.post("/api/v1/addresses", json={"label": "US", "postal_code": "94105", "country": "us"})
    assert us.status_code == 201 and us.json()["country"] == "US"

    await client.post(f"/api/v1/addresses/{office['id']}/default")
    listed = (await client.get("/api/v1/addresses")).json()["addresses"]
    assert [a["label"] for a in listed][0] == "Office" and sum(a["is_default"] for a in listed) == 1

    await client.delete(f"/api/v1/addresses/{office['id']}")
    after = (await client.get("/api/v1/addresses")).json()["addresses"]
    assert len(after) == 2 and sum(a["is_default"] for a in after) == 1       # deleting the default hands the default to another address


@pytest.mark.asyncio
async def test_landed_options_use_only_stated_shipping_and_the_users_own_forwarder_entries(client, db_session, monkeypatch):
    async def _no_network(*a, **k):
        return 0
    monkeypatch.setattr("app.services.store_delivery.refresh_listings", _no_network)
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.enums import CountryCode, StoreStatus, StoreTier

    store = Store(name="US Shop", domain="usshop.example", slug="usshop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)
    product = Product(canonical_name="Gadget", category="General")
    db_session.add_all([store, product])
    await db_session.flush()
    db_session.add(StoreProduct(product_id=product.id, store_id=store.id, url="https://usshop.example/p/1", current_price=100.0, currency="USD", in_stock=True))
    await db_session.commit()

    await client.post("/api/v1/addresses", json=HOME)
    profile = (await client.post("/api/v1/shipping/profiles", json={
        "name": "MyForwarder", "kind": "forwarder", "rates_url": "https://forwarder.example/rates", "ship_from_country": "US", "ship_to_country": "IN",
        "currency": "USD", "fee_flat": 15.0, "fee_percent_of_price": 10.0, "fee_per_kg": 8.0})).json()
    assert (await client.post("/api/v1/shipping/profiles", json={"name": "Bad", "rates_url": "http://not-https.example"})).status_code == 422

    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id})).json()
    direct = next(o for o in body["options"] if o["profile"] is None and not o.get("estimated"))
    assert direct["total"] is None and "does not state a shipping price" in direct["note"]           # unknown stays unknown
    via = next(o for o in body["options"] if o["profile"] and o["profile"]["id"] == profile["id"])
    assert via["total"] is None and any("weight" in m for m in via["fee"]["missing"])        # per-kg rate but no weight: no made-up total

    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id, "weight_kg": 2})).json()
    via = next(o for o in body["options"] if o["profile"])
    assert via["fee"]["total"] == 41.0                                                         # 15 flat + 10% of 100 + 2 kg x 8
    assert via["total"] is None and any("shipping" in m for m in via["total_missing"])        # the store's own shipping is not stated: no total, and the reason says so
    from sqlalchemy import update
    await db_session.execute(update(StoreProduct).where(StoreProduct.product_id == product.id).values(shipping_cost=0.0))
    await db_session.commit()
    body = (await client.get("/api/v1/shipping/landed", params={"product_id": product.id, "weight_kg": 2})).json()
    via = next(o for o in body["options"] if o["profile"])
    assert via["total"] is None and "YOUR entry" in via["note"]            # a US store page's shipping is not a figure for delivery to India: no total
    assert "use only figures a store page stated" in body["disclaimer"] and "estimated" in body["disclaimer"]


def test_return_window_and_delivery_time_come_only_from_the_stores_structured_data():
    offer = {"hasMerchantReturnPolicy": {"merchantReturnDays": 30, "returnFees": "https://schema.org/FreeReturn"},
             "shippingDetails": {"deliveryTime": {"handlingTime": {"unitCode": "DAY", "minValue": 0, "maxValue": 1}, "transitTime": {"unitCode": "DAY", "minValue": 2, "maxValue": 5}}}}
    got = details_from_jsonld_offer(offer, "USD", "shop.example")
    assert got["return_days"] == 30 and "free" in got["return_policy_text"] and (got["delivery_min_days"], got["delivery_max_days"]) == (2, 6)
    none = details_from_jsonld_offer({}, "USD", "shop.example")
    assert "return_days" not in none and "delivery_min_days" not in none                      # nothing stated, nothing stored
    hours = details_from_jsonld_offer({"shippingDetails": {"deliveryTime": {"transitTime": {"unitCode": "HUR", "minValue": 2, "maxValue": 5}}}}, "USD", "shop.example")
    assert "delivery_min_days" not in hours                                                   # another unit is not guessed into days


AMZ = "https://www.amazon.in/dp/B0FAKEDELV1"
PAGE_DELIVERABLE = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Widget Pro 500","offers":{"@type":"Offer","price":"4999.00","priceCurrency":"INR","availability":"https://schema.org/InStock"}}</script></head><body><span id="productTitle">Widget Pro 500</span>
<span id="glow-ingress-line2">Bengaluru 560001</span>
<div id="corePriceDisplay_desktop_feature_div"><span class="priceToPay"><span class="a-offscreen">₹4,999.00</span></span></div>
<div id="mir-layout-DELIVERY_BLOCK-slot-PRIMARY_DELIVERY_MESSAGE_LARGE"><span>FREE delivery Thursday, 23 October</span></div>
<input id="add-to-cart-button" type="submit"></body></html>"""
PAGE_CANNOT = """<html><body><span id="productTitle">Widget Pro 500</span><span id="glow-ingress-line2">Imphal 795001</span>
<div id="outOfStock"><span>This item cannot be shipped to your selected delivery location. Please choose a different delivery location.</span></div></body></html>"""


@pytest.mark.asyncio
async def test_the_extension_keeps_the_delivery_message_and_location_the_page_showed_in_the_users_browser(client):
    first = (await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PAGE_DELIVERABLE})).json()
    assert first["success"] is True
    listing = next(l for l in (await client.get(f"/api/v1/products/{first['product_id']}")).json()["listings"])
    assert listing["delivery_text"] == "FREE delivery Thursday, 23 October" and listing["delivery_location_text"] == "Bengaluru 560001"
    assert listing["ships_to_postal"] is True and listing["delivery_observed_at"]

    await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PAGE_CANNOT})
    listing = next(l for l in (await client.get(f"/api/v1/products/{first['product_id']}")).json()["listings"])
    assert listing["ships_to_postal"] is False and listing["delivery_location_text"] == "Imphal 795001"
    assert listing["in_stock"] is True and listing["ships_to_location"] is False      # cannot-ship is a location fact: stock keeps its last known value
