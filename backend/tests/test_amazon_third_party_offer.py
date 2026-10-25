"""Amazon.in "No featured offers" with "1 option New ₹1,47,860": the listing has no price of its own; the other seller's offer is kept apart."""
from app.scraper.stores import get_parser_for_url

URL = "https://www.amazon.in/dp/B0FAKE5060"
PAGE = """<html><body><span id="productTitle">ASUS Dual GeForce RTX 5060 Ti 16GB</span>
<div id="outOfStockBuyBox_feature_div"><span>No featured offers available</span></div>
<div id="buybox-see-all-buying-choices"><span>1 option from</span><span> New ₹1,47,860.00</span></div>
<div id="similarities_feature_div"><span class="a-price"><span class="a-offscreen">₹9,999.00</span></span></div></body></html>"""


def test_no_featured_offers_keeps_no_price_and_stores_the_third_party_offer_apart():
    data = get_parser_for_url(URL).parse(PAGE, URL)
    assert data is not None
    assert data.price is None and data.in_stock is False
    assert data.other_offer_price == 147860.0 and data.availability_detail == "third_party_only"


import pytest
from sqlalchemy import select

from app.models.store_product import StoreProduct

AMZ = "https://www.amazon.in/dp/B0FAKE5060"
PRICED = """<html><body><span id="productTitle">ASUS Dual GeForce RTX 5060 Ti 16GB</span>
<div id="corePriceDisplay_desktop_feature_div"><span class="priceToPay"><span class="a-offscreen">₹1,04,750.00</span></span></div>
<input id="add-to-cart-button" type="submit" name="submit.add-to-cart"></body></html>"""


@pytest.mark.asyncio
async def test_a_tracked_amazon_listing_learns_that_it_is_no_longer_sold_by_amazon(client, db_session):
    first = (await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PRICED})).json()
    assert first.get("product_id")
    again = await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PAGE})
    assert again.status_code == 200
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    await db_session.refresh(listing)
    assert listing.in_stock is False and listing.availability_detail == "third_party_only" and listing.other_offer_price == 147860.0
    assert listing.current_price == 104750.0        # the last real reading stays on record; the UI marks it as not purchasable


@pytest.mark.asyncio
async def test_becoming_unavailable_is_recorded_as_a_stock_event_for_the_chart(client):
    first = (await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PRICED})).json()
    await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PAGE})
    detail = (await client.get(f"/api/v1/products/{first['product_id']}")).json()
    assert [(e["in_stock"], e["stock_status"]) for e in detail["stock_events"]] == [(False, "third_party_only")]
    assert [h["price"] for h in detail["price_history"]] == [104750.0]          # no price is invented for the unavailable period
    # reading the same state again adds nothing
    await client.post("/api/v1/extension/ingest", json={"url": AMZ, "html": PAGE})
    assert len((await client.get(f"/api/v1/products/{first['product_id']}")).json()["stock_events"]) == 1
