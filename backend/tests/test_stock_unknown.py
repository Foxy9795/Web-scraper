"""Phase 2: stock is only 'known' when the page said something; a default True is never a restock."""
import json

import pytest

from app.scraper.base_parser import ScrapedData
from app.scraper.jsonld_extractor import extract_schema_jsonld
from tests.test_price_integrity import _listing_state, seeded_listing  # noqa: F401


# ── ScrapedData semantics ─────────────────────────────────────────────────────────────────────────
def test_default_is_unknown_but_still_a_bool():
    d = ScrapedData(title="Widget", price=10.0)
    assert d.in_stock is True and d.in_stock_known is False and d.stock_status == "unknown"


def test_explicit_evidence_marks_known():
    assert ScrapedData(title="W", price=1.0, in_stock=False).stock_status == "out_of_stock"          # False is never a default
    assert ScrapedData(title="W", price=1.0, in_stock=True, in_stock_known=True).stock_status == "in_stock"
    d = ScrapedData(title="W", price=1.0)
    d.in_stock = True                                                                                  # an extractor observed it
    assert d.stock_status == "in_stock"
    d2 = ScrapedData(title="W", price=1.0)
    d2.in_stock = False
    assert d2.stock_status == "out_of_stock"


def test_to_dict_exposes_stock_status():
    assert ScrapedData(title="W", price=1.0).to_dict()["stock_status"] == "unknown"


def _ld(offer):
    node = {"@context": "https://schema.org", "@type": "Product", "name": "Mirrorless Camera", "offers": offer}
    return f'<html><head><script type="application/ld+json">{json.dumps(node)}</script></head></html>'


def test_jsonld_without_availability_is_unknown():
    d = extract_schema_jsonld(_ld({"@type": "Offer", "price": "799", "priceCurrency": "USD"}), "https://shop.com/p/camera")
    assert d.price == 799.0 and d.stock_status == "unknown"


def test_jsonld_with_availability_is_known():
    inn = extract_schema_jsonld(_ld({"@type": "Offer", "price": "799", "priceCurrency": "USD", "availability": "https://schema.org/InStock"}), "https://shop.com/p/camera")
    out = extract_schema_jsonld(_ld({"@type": "Offer", "price": "799", "priceCurrency": "USD", "availability": "https://schema.org/OutOfStock"}), "https://shop.com/p/camera")
    assert inn.stock_status == "in_stock" and out.stock_status == "out_of_stock"


# ── scheduler: unknown never flips stock or fires a restock alert ─────────────────────────────────
async def _run(monkeypatch, product_id, scraped, fired):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    async def fake_slot(_domain):
        return None

    async def fake_scrape(_url):
        return scraped, "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    monkeypatch.setattr(notifications, "trigger_restock_alert", lambda **kw: fired.append(kw))
    await scheduler.check_single_product(product_id)


async def _set_stock(listing_id, in_stock):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as session:
        row = await session.get(StoreProduct, listing_id)
        row.in_stock = in_stock
        row.stock_status = "in_stock" if in_stock else "out_of_stock"
        row.last_scraped_at = None
        await session.commit()


async def _row(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as session:
        r = await session.get(StoreProduct, listing_id)
        return r.in_stock, r.stock_status


@pytest.mark.asyncio
async def test_unknown_stock_does_not_cause_a_restock(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _set_stock(listing_id, False)
    fired = []
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD"), fired)  # stock never stated
    assert fired == []                                   # no false "back in stock!"
    assert await _row(listing_id) == (False, "unknown")  # last known value kept, status says we do not know now


@pytest.mark.asyncio
async def test_known_in_stock_after_out_of_stock_is_a_restock(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _set_stock(listing_id, False)
    fired = []
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD", in_stock=True, in_stock_known=True), fired)
    assert len(fired) == 1
    assert await _row(listing_id) == (True, "in_stock")


@pytest.mark.asyncio
async def test_known_out_of_stock_is_recorded(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    fired = []
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD", in_stock=False), fired)
    assert await _row(listing_id) == (False, "out_of_stock") and fired == []
