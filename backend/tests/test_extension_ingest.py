"""The browser extension's ingest endpoint must obey the same rules as a server scrape (trust gate, page type, price sanity, canonical URL)."""
import pytest
from sqlalchemy import select

from app.models.store_product import StoreProduct

PDP = """<html><head><title>Linen Shirt Navy | Example Store</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Linen Shirt Navy","image":"https://img.example-store.com/s.jpg",
"sku":"LS-NAVY","offers":{"@type":"Offer","price":"%s","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head>
<body><h1>Linen Shirt Navy</h1><button>Add to cart</button></body></html>"""

CATEGORY = """<html><head><title>Shirts | Example Store</title>
<script type="application/ld+json">{"@type":"CollectionPage","name":"Shirts"}</script><meta property="og:price:amount" content="19.00"></head>
<body><h1>Shirts</h1><button>Add to cart</button></body></html>"""

TERMS = """<html><head><title>Terms and Conditions | Example Store</title></head>
<body><h1>Terms and Conditions</h1><p>Membership costs $1,999.00 per year.</p></body></html>"""

URL = "https://www.example-store.com/products/linen-shirt-navy"


async def _post(client, url, html, title="x"):
    resp = await client.post("/api/v1/extension/ingest", json={"url": url, "html": html, "title": title})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _listings(db_session):
    return (await db_session.execute(select(StoreProduct))).scalars().all()


@pytest.mark.asyncio
async def test_a_product_page_is_stored_with_real_evidence_not_defaults(client, db_session):
    body = await _post(client, URL + "?utm_source=newsletter&ref=abc", PDP % "49.99")
    assert body["success"] is True and body["price"] == 49.99 and body["currency"] == "USD"
    (listing,) = await _listings(db_session)
    assert listing.url == URL                                  # tracking parameters stripped: one canonical listing
    assert listing.scrape_layer_used == "BROWSER_EXTENSION"    # provenance: seen in the user's own browser
    assert listing.price_source == "PAGE_STRUCTURED"
    assert listing.in_stock is True


@pytest.mark.asyncio
async def test_the_same_product_with_other_tracking_parameters_updates_one_listing(client, db_session):
    await _post(client, URL + "?utm_source=a", PDP % "49.99")
    await _post(client, URL + "?gclid=zzz", PDP % "47.50")
    (listing,) = await _listings(db_session)
    assert listing.current_price == 47.5


@pytest.mark.asyncio
async def test_a_category_page_is_not_tracked_as_a_product(client, db_session):
    body = await _post(client, "https://www.example-store.com/shirts/cat/shirts-c1234567.html", CATEGORY)
    assert body["success"] is False and body["error"]
    assert await _listings(db_session) == []


@pytest.mark.asyncio
async def test_collection_markup_is_rejected_even_on_a_plain_url(client, db_session):
    body = await _post(client, "https://www.example-store.com/spring-edit", CATEGORY)
    assert body["success"] is False
    assert await _listings(db_session) == []


@pytest.mark.asyncio
async def test_a_terms_page_with_a_price_is_not_a_product(client, db_session):
    body = await _post(client, "https://www.example-store.com/terms-and-conditions-of-membership", TERMS)
    assert body["success"] is False
    assert await _listings(db_session) == []


@pytest.mark.asyncio
async def test_an_implausible_jump_is_held_and_does_not_replace_the_price(client, db_session):
    await _post(client, URL, PDP % "49.99")
    await _post(client, URL, PDP % "4999.00")                  # a 100x scale error from a broken page
    (listing,) = await _listings(db_session)
    assert listing.current_price == 49.99


@pytest.mark.asyncio
async def test_quick_price_recognises_a_tracked_url_that_carries_tracking_parameters(client):
    await _post(client, URL, PDP % "49.99")
    resp = await client.get("/api/v1/extension/quick-price", params={"url": URL + "?utm_campaign=spring"})
    assert resp.json()["is_tracked"] is True


@pytest.mark.asyncio
async def test_no_title_means_nothing_is_stored(client, db_session):
    html = PDP.replace('"name":"Linen Shirt Navy",', "").replace("<h1>Linen Shirt Navy</h1>", "").replace("Linen Shirt Navy | Example Store", "Example Store")
    body = await _post(client, URL, html, title="Example Store")
    assert body["success"] is False
    assert await _listings(db_session) == []


@pytest.mark.asyncio
async def test_the_target_price_from_the_popup_becomes_a_price_alert(client, db_session):
    from app.models.alert import PriceAlert
    resp = await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % "49.99", "target_price": 39.0})
    assert resp.json()["success"] is True
    alerts = (await db_session.execute(select(PriceAlert))).scalars().all()
    assert len(alerts) == 1 and alerts[0].target_price == 39.0 and alerts[0].currency == "USD"
    await client.post("/api/v1/extension/ingest", json={"url": URL, "html": PDP % "49.99", "target_price": 35.0})   # same product again: updated, not duplicated
    alerts = (await db_session.execute(select(PriceAlert))).scalars().all()
    assert len(alerts) == 1 and alerts[0].target_price == 35.0


@pytest.mark.asyncio
async def test_quick_price_reports_where_the_price_came_from_and_when_a_browser_refresh_helps(client):
    await _post(client, URL, PDP % "49.99")
    body = (await client.get("/api/v1/extension/quick-price", params={"url": URL})).json()
    assert body["is_tracked"] is True
    assert body["source_label"] == "your browser"          # this listing only ever came from the user's own browser
    assert body["last_seen_at"]
    assert body["needs_browser_refresh"] is True           # owner's rule: opening a TRACKED page reads it (the extension itself throttles to once per 10 minutes per page)


GALLERY_PAGE = """<html><head><title>Kenstar Desert Air Cooler 90L | Example Electronics</title>
<script type="application/ld+json">{"@type":"Product","name":"Kenstar 90 Ltrs Desert Air Cooler","sku":"200261","offers":{"@type":"Offer","price":"11990","priceCurrency":"INR","availability":"https://schema.org/InStock"}}</script>
<meta property="og:image" content="https://www.example-electronics.com/content/dam/common/header/images/site-logo.svg"></head>
<body><img src="/content/dam/home/images/banner/summer-sale.jpg"><img src="/content/dam/feedback/close.png">
<div class="product-gallery"><img src="/media/catalog/product/2/0/200261_1_.jpg"><img src="/media/catalog/product/2/0/200261_2_.jpg"></div>
<h1>Kenstar 90 Ltrs Desert Air Cooler</h1><button>Add to cart</button></body></html>"""


@pytest.mark.asyncio
async def test_the_extension_stores_the_products_own_photo_not_a_banner_or_a_logo(client, db_session):
    from app.models.product import Product
    url = "https://www.example-electronics.com/p/200261/kenstar-90-ltrs-desert-air-cooler"
    body = await _post(client, url, GALLERY_PAGE)
    assert body["success"] is True and body["price"] == 11990.0 and body["currency"] == "INR"
    product = (await db_session.execute(select(Product))).scalars().first()
    assert product.image_url and product.image_url.endswith("200261_1_.jpg"), product.image_url


@pytest.mark.asyncio
async def test_a_price_drop_seen_only_by_the_browser_fires_the_alert(client, db_session, monkeypatch):
    """Alerts used to run only in the scheduler: a store readable only through the owner's browser never alerted (second advisor review, 2026-11-01)."""
    from app.models.alert import PriceAlert
    from app.models.user import User
    from app.services import notifications
    from app.services.email import email_service
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    monkeypatch.setattr(email_service, "send_price_alert_email", lambda **kw: True, raising=False)
    first = await _post(client, URL, PDP % "49.99")
    user = User(email="browser-alert@example.com", hashed_password="x", full_name="Browser Alert")
    db_session.add(user)
    await db_session.flush()
    alert = PriceAlert(user_id=user.id, product_id=first["product_id"], target_price=45.0, currency="USD")
    db_session.add(alert)
    await db_session.flush()
    alert_id = alert.id
    await db_session.commit()
    await _post(client, URL, PDP % "39.99")
    db_session.expire_all()
    fired = (await db_session.get(PriceAlert, alert_id)).last_triggered_at
    assert fired is not None                                   # the browser reading crossed the target: the alert fired through the shared evaluator


PDP_OOS = PDP.replace("https://schema.org/InStock", "https://schema.org/OutOfStock").replace("<button>Add to cart</button>", "<p>Sold out</p>")


@pytest.mark.asyncio
async def test_a_held_reading_changes_neither_the_price_nor_the_stock(client, db_session):
    """Critic round 5 (2026-11-01): a 100x reading was held for its price but still flipped the listing to in stock (and fired a restock)."""
    await _post(client, URL, PDP % "49.99")
    await _post(client, URL, PDP_OOS % "49.99")
    (listing,) = await _listings(db_session)
    assert listing.in_stock is False
    await _post(client, URL, PDP % "4999.00")                  # 100x: implausible, held
    db_session.expire_all()
    (listing,) = await _listings(db_session)
    assert listing.current_price == 49.99 and listing.in_stock is False
    assert (listing.scrape_error or "").startswith("Price change held")


@pytest.mark.asyncio
async def test_consistent_later_readings_confirm_a_held_jump(client, db_session):
    """A real change seen only by the browser must not stay held for ever: three consistent readings in a row confirm it (the scheduler's rule)."""
    await _post(client, URL, PDP % "49.99")
    for _ in range(3):
        await _post(client, URL, PDP % "4999.00")
    db_session.expire_all()
    (listing,) = await _listings(db_session)
    assert listing.current_price == 4999.0
