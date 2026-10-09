"""Phase 2: remembered selectors — drift detection and last-known-selector fallback (scraper/selector_memory.py)."""
import json

import pytest

from app.scraper import selector_memory as sm
from app.scraper.cascade import SELECTOR_HINT, ScraperCascade
from app.scraper.stores import get_parser_for_url
from tests.test_price_integrity import seeded_listing  # noqa: F401

URL = "https://www.example-shop.com/p/linen-shirt-navy"


def _extract(html, hint):
    token = SELECTOR_HINT.set(hint)
    try:
        return ScraperCascade()._extract_product_from_html(html, URL, "example-shop.com", get_parser_for_url(URL), "L1_HTTPX")
    finally:
        SELECTOR_HINT.reset(token)


def _ld_page(price, body=""):
    ld = {"@context": "https://schema.org", "@type": "Product", "name": "Linen Shirt Navy",
          "offers": {"@type": "Offer", "price": price, "priceCurrency": "USD", "availability": "https://schema.org/InStock"}}
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body><h1>Linen Shirt Navy</h1>{body}</body></html>'


# ── unit ──────────────────────────────────────────────────────────────────────────────────────────
def test_replayable_prefixes():
    assert sm.replayable("css:.price-now") and sm.replayable("amazon_dom:#corePrice .a-offscreen")
    assert not sm.replayable("jsonld:schema.org/Product") and not sm.replayable("schemer:extractive_span_pointer")
    assert not sm.replayable(None) and not sm.replayable("css:")


def test_replay_price_reads_skips_carousels_and_survives_bad_selectors():
    html = '<div class="swiper-slide"><span class="amt">$4.99</span></div><div class="buy"><span class="amt">$59.00</span></div>'
    assert sm.replay_price(html, "css:.amt") == 59.0                    # the carousel's price is skipped
    assert sm.replay_price(html, "css:.nope") is None
    assert sm.replay_price(html, "css:[[[") is None                      # invalid selector must not raise
    assert sm.replay_price(html, "jsonld:foo") is None


def test_compare():
    assert sm.compare(49.0, 49.0) == sm.STABLE and sm.compare(49.3, 49.0) == sm.STABLE
    assert sm.compare(None, 49.0) == sm.DRIFTED and sm.compare(99.0, 49.0) == sm.CONFLICT


# ── cascade ───────────────────────────────────────────────────────────────────────────────────────
def test_no_hint_means_no_status():
    data, _ = _extract(_ld_page("49.00"), None)
    assert data.price == 49.0 and data.selector_status is None


def test_stable_drifted_and_conflict_statuses():
    stable, _ = _extract(_ld_page("49.00", '<b class="amt">$49.00</b>'), "css:.amt")
    drifted, _ = _extract(_ld_page("49.00", '<b class="renamed">$49.00</b>'), "css:.amt")        # layout changed: .amt is gone
    conflict, _ = _extract(_ld_page("49.00", '<b class="amt">$99.00</b>'), "css:.amt")
    assert (stable.selector_status, drifted.selector_status, conflict.selector_status) == ("stable", "drifted", "conflict")
    assert stable.price == drifted.price == conflict.price == 49.0       # drift never changes the extracted price


def test_remembered_selector_recovers_a_page_generic_extraction_cannot_read(monkeypatch):
    html = '<html><body><h1>Linen Shirt Navy</h1><div class="zz-amt">$59.00</div><button>Add to cart</button></body></html>'
    # Simulate a layout the generic heuristics miss (they are good enough that a hand-made page rarely defeats them).
    monkeypatch.setattr(ScraperCascade, "_extract_product_from_html_core", lambda self, *a, **k: (None, "L1_HTTPX"))
    data_without, _ = _extract(html, None)
    assert data_without is None                                           # no hint -> nothing
    data, tag = _extract(html, "css:.zz-amt")
    assert data is not None and data.price == 59.0 and tag.endswith("_SELECTOR_MEMORY")
    assert data.winning_selector == "css:.zz-amt" and data.price_source == "PAGE_DOM" and data.selector_status == "stable"


def test_fallback_still_goes_through_the_trust_gate(monkeypatch):
    monkeypatch.setattr(ScraperCascade, "_extract_product_from_html_core", lambda self, *a, **k: (None, "L1_HTTPX"))
    html = '<html><body><h1>Linen Shirt Navy</h1><div class="zz-amt">$0.99</div></body></html>'
    data, _ = _extract(html, "css:.zz-amt")
    assert data is None or not data.price                                 # placeholder-looking price is rejected, memory or not
    carousel = '<html><body><h1>Linen Shirt Navy</h1><section class="related-products"><div class="zz-amt">$4.99</div></section></body></html>'
    data, _ = _extract(carousel, "css:.zz-amt")
    assert data is None or not data.price                                 # and a related-products price is never "remembered"


def test_base_parser_now_stores_a_replayable_selector():
    html = '<html><body><h1>Linen Shirt Navy</h1><div class="product-info"><span class="price">$59.00</span></div></body></html>'
    data = get_parser_for_url(URL).parse(html, URL)
    assert data.price == 59.0 and sm.replayable(data.winning_selector)
    assert sm.replay_price(html, data.winning_selector) == 59.0           # round trip: what we store, we can replay


# ── scheduler passes the stored selector and records drift ────────────────────────────────────────
@pytest.mark.asyncio
async def test_scheduler_exposes_the_stored_selector_and_logs_drift(seeded_listing, monkeypatch):  # noqa: F811
    import app.services.scheduler as scheduler
    from app.core.database import AsyncSessionLocal
    from app.models.scrape_attempt import ScrapeAttempt
    from app.models.store_product import StoreProduct
    from app.scraper import polite_scraper
    from app.scraper.base_parser import ScrapedData
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications
    from sqlalchemy import select

    product_id, listing_id = seeded_listing
    async with AsyncSessionLocal() as s:
        sp = await s.get(StoreProduct, listing_id)
        sp.winning_selector = "css:.amt"
        sp.last_scraped_at = None
        await s.commit()

    seen = {}

    async def fake_slot(_d):
        return None

    async def fake_scrape(_url):
        seen["hint"] = SELECTOR_HINT.get()                                  # what the cascade would see inside the task
        d = ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD", winning_selector="jsonld:schema.org/Product")
        d.selector_status = "drifted"
        return d, "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    await scheduler.check_single_product(product_id)

    assert seen["hint"] == "css:.amt"
    async with AsyncSessionLocal() as s:
        sp = await s.get(StoreProduct, listing_id)
        assert sp.winning_selector == "jsonld:schema.org/Product"           # the new winning selector replaces the dead one
        attempt = (await s.execute(select(ScrapeAttempt).where(ScrapeAttempt.store_product_id == listing_id))).scalars().first()
        assert attempt.success is True and attempt.error_category == "SELECTOR_DRIFTED"
    assert SELECTOR_HINT.get() is None                                        # the hint does not leak out of the scheduler task


@pytest.mark.asyncio
async def test_health_report_surfaces_selector_drift(seeded_listing):  # noqa: F811
    from datetime import datetime, timezone
    from app.core.database import AsyncSessionLocal
    from app.models.scrape_attempt import ScrapeAttempt
    from app.models.store_product import StoreProduct
    from app.services.scrape_health import compute_scrape_health_report

    _, listing_id = seeded_listing
    async with AsyncSessionLocal() as s:
        sp = await s.get(StoreProduct, listing_id)
        for cat in ("SELECTOR_DRIFTED", "SELECTOR_DRIFTED", "SELECTOR_CONFLICT", None):
            s.add(ScrapeAttempt(store_id=sp.store_id, store_product_id=listing_id, url=sp.url, success=True, layer_used="L1_HTTPX",
                                error_category=cat, attempted_at=datetime.now(timezone.utc)))
        s.add(ScrapeAttempt(store_id=sp.store_id, store_product_id=listing_id, url=sp.url, success=False, layer_used="FAILED",
                            error_category="PRICE_EXTRACTION_FAILED", error_message="x", attempted_at=datetime.now(timezone.utc)))
        await s.commit()
        report = await compute_scrape_health_report(s)

    store = next(x for x in report["stores"] if x["domain"] == "sanity-shop.example")
    assert store["selector_drift_events"] == 3 and store["selector_drift_rate_pct"] == 75.0     # 3 of 4 successes
    assert store["failure_categories"] == {"PRICE_EXTRACTION_FAILED": 1}
    assert store["needs_attention"] is True
    assert report["summary"]["stores_with_selector_drift"] == 1 and report["summary"]["stores_needing_attention"] >= 1


# ── selector induction (the "re-learn" half of self-healing) ──────────────────────────────────────
SHOP = '''<html><body>
<div class="related-products"><span class="price">$4.99</span></div>
<div id="pdp" class="product-info"><h1>Linen Shirt Navy</h1>
  <div class="price-box"><s class="was">$79.00</s><span class="css-1d0jf8e price-now" itemprop="price">$59.00</span></div>
</div></body></html>'''


@pytest.mark.parametrize("cls,dynamic", [
    ("price-now", False), ("product-price", False), ("price--withoutTax", False), ("price__label", False), ("buy-box", False), ("pdp", False),
    ("css-1d0jf8e", True), ("_16fu6t1", True), ("sc-bdVaJa", True), ("jsx-123456", True), ("Price_price__3xk9a", True), ("a1b2c3d4", True),
])
def test_hashed_class_names_are_never_used(cls, dynamic):
    assert sm._is_dynamic_class(cls) is dynamic


def test_induce_finds_the_price_element_and_round_trips():
    sel = sm.induce_selector(SHOP, 59.0)
    assert sel and sel.startswith("css:")
    assert sm.replay_price(SHOP, sel) == 59.0                     # the whole point: what we learn, we can replay
    assert "css-1d0jf8e" not in sel                               # no hashed class name
    assert sm.induce_selector(SHOP, 4.99) is None                 # the carousel price is a disqualified node
    assert sm.induce_selector(SHOP, 79.0) is None                 # the strikethrough list price is not the selling price
    assert sm.induce_selector(SHOP, 123.45) is None               # a price that is not on the page
    assert sm.induce_selector("", 59.0) is None and sm.induce_selector(SHOP, 0) is None and sm.induce_selector(SHOP, None) is None


def test_induce_prefers_stable_anchors_and_survives_unrelated_markup_changes():
    sel = sm.induce_selector(SHOP, 59.0)
    # the selector must not depend on the unrelated carousel, so adding another block elsewhere keeps it working
    changed = SHOP.replace("<h1>", "<div class='promo-banner'>SALE</div><h1>")
    assert sm.replay_price(changed, sel) == 59.0


def test_induce_uses_an_ancestor_when_the_element_has_only_hashed_classes():
    html = '<html><body><div id="buybox"><span class="css-9x8y7z6">$59.00</span></div></body></html>'
    sel = sm.induce_selector(html, 59.0)
    assert sel and "#buybox" in sel and "css-9x8y7z6" not in sel and sm.replay_price(html, sel) == 59.0
    assert sm.induce_selector('<html><body><div><span class="css-9x8y7z6">$59.00</span></div></body></html>', 59.0) is None   # nothing stable to anchor on


def test_induce_is_bounded():
    assert sm.induce_selector("<html>" + "x" * (sm.MAX_INDUCE_HTML_CHARS + 1), 59.0) is None


# cascade: structured-data pages learn a selector, and drift re-learns it
def _ld(price, dom):
    return _ld_page(price, dom)


def test_cascade_learns_a_selector_for_a_structured_data_page():
    data, _ = _extract(_ld("59.00", '<div id="buybox"><span class="amt">$59.00</span></div>'), None)
    assert data.price == 59.0 and sm.replayable(data.winning_selector)


def test_cascade_keeps_the_proven_selector_when_it_is_stable():
    page = _ld("59.00", '<div id="buybox"><span class="amt">$59.00</span></div>')
    first, _ = _extract(page, None)
    second, _ = _extract(page, first.winning_selector)
    assert second.selector_status == "stable" and second.winning_selector == first.winning_selector


def test_cascade_heals_after_a_layout_change():
    old_page = _ld("59.00", '<div id="buybox"><span class="amt">$59.00</span></div>')
    learned, _ = _extract(old_page, None)
    new_page = _ld("59.00", '<section id="purchase"><b class="cost">$59.00</b></section>')   # the store redesigned its price block
    healed, _ = _extract(new_page, learned.winning_selector)
    assert healed.selector_status == "drifted"                       # the old selector stopped matching ...
    assert healed.winning_selector != learned.winning_selector and sm.replay_price(new_page, healed.winning_selector) == 59.0   # ... and a new one was learned
    again, _ = _extract(new_page, healed.winning_selector)
    assert again.selector_status == "stable"                          # next scrape is quiet again


def test_cascade_does_not_learn_a_selector_that_disagrees_with_the_structured_price():
    page = _ld("49.00", '<div id="buybox"><span class="amt">$99.00</span></div>')   # DOM shows a different number than JSON-LD
    data, _ = _extract(page, None)
    assert data.price == 49.0 and not sm.replayable(data.winning_selector)
