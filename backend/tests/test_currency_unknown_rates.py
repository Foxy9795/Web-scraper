"""
test_currency_unknown_rates.py - a currency with no exchange rate must never be converted at an invented rate.

`convert_currency` used to fall back to a rate of 1.0 for an unknown code, so a RUB 5,000 listing became "5,000" in every other
currency (and "cheaper" than a USD 60 one). It now returns None, and every caller either skips the amount (anything that ranks or
sums across stores) or shows the store's own price in its own currency.

RUB is used as the example of a currency outside the baseline table. `fetch_live_exchange_rates` (really called by
test_currency_and_images.py) adds every currency the FX API knows to the shared table, so the autouse fixture below removes RUB
for each test instead of relying on test order.
"""

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio

from app.models.enums import CountryCode, DataSource, StoreStatus, StoreTier
from app.services import currency as fx
from app.services.currency import (
    EXCHANGE_RATES,
    convert_currency,
    convert_or_native,
    currency_service,
    display_currency_for,
    format_currency_amount,
    has_exchange_rate,
)

FIXTURES = Path(__file__).parent / "fixtures" / "html" / "currency"


@pytest.fixture(autouse=True)
def rub_has_no_rate(monkeypatch):
    monkeypatch.delitem(fx.EXCHANGE_RATES, "RUB", raising=False)
    monkeypatch.delitem(fx.EXCHANGE_RATES, "ZZZ", raising=False)
    monkeypatch.setattr(fx, "_WARNED_NO_RATE", set())


# --------------------------------------------------------------------------- convert_currency


def test_unknown_currency_converts_to_none_in_both_directions():
    assert convert_currency(5000.0, "RUB", "USD") is None
    assert convert_currency(60.0, "USD", "RUB") is None
    assert convert_currency(100.0, "ZZZ", "INR") is None
    assert convert_currency(100.0, "INR", "ZZZ") is None
    assert not has_exchange_rate("RUB") and has_exchange_rate("usd") and has_exchange_rate("INR")


def test_known_currencies_convert_exactly_as_before():
    assert convert_currency(100.0, "USD", "INR") == round(100.0 * EXCHANGE_RATES["INR"], 2)
    assert convert_currency(8685.0, "INR", "USD") == pytest.approx(8685.0 / EXCHANGE_RATES["INR"], abs=0.01)
    assert convert_currency(50.0, "USD", "USD") == 50.0
    assert convert_currency(100.0, "eur", " gbp ") == round(100.0 / EXCHANGE_RATES["EUR"] * EXCHANGE_RATES["GBP"], 2)
    assert convert_currency(10.0, None, "USD") == 10.0          # a missing source currency still means USD


def test_the_same_currency_and_empty_amounts_need_no_rate():
    assert convert_currency(5000.0, "RUB", "RUB") == 5000.0
    assert convert_currency(5000.0, "rub", "RUB") == 5000.0
    assert convert_currency(0, "RUB", "USD") == 0.0
    assert convert_currency(None, "RUB", "USD") == 0.0
    assert convert_currency(-3.0, "RUB", "USD") == 0.0


def test_a_missing_rate_is_reported_once_per_code(caplog):
    with caplog.at_level(logging.WARNING, logger="pricehound.currency"):
        for _ in range(5):
            assert convert_currency(10.0, "RUB", "USD") is None
        convert_currency(10.0, "ZZZ", "USD")
    messages = [r.getMessage() for r in caplog.records if "No exchange rate" in r.getMessage()]
    assert len(messages) == 2 and any("'RUB'" in m for m in messages) and any("'ZZZ'" in m for m in messages)


def test_the_baseline_table_holds_no_placeholder_rates():
    assert all(isinstance(rate, (int, float)) and rate > 0 for rate in EXCHANGE_RATES.values())
    assert EXCHANGE_RATES["USD"] == 1.0
    # every currency the baseline lists must actually convert
    for code in EXCHANGE_RATES:
        assert convert_currency(10.0, "USD", code) is not None


def test_convert_or_native_keeps_the_label_true():
    assert convert_or_native(100.0, "USD", "INR") == (round(100.0 * EXCHANGE_RATES["INR"], 2), "INR")
    assert convert_or_native(5000.0, "RUB", "USD") == (5000.0, "RUB")       # not converted, still labelled RUB
    assert convert_or_native(60.0, "usd", "rub") == (60.0, "USD")
    assert convert_or_native(None, "RUB", "USD") == (None, "USD")


def test_display_currency_for_falls_back_to_the_listings_own_currency():
    assert display_currency_for(["RUB", "USD"], "EUR") == ("EUR", True)      # one listing converts: the requested currency is used
    assert display_currency_for(["RUB"], "USD") == ("RUB", False)            # nothing converts: figures stay in RUB
    assert display_currency_for(["ZZZ", "RUB", "RUB"], "usd") == ("RUB", False)
    assert display_currency_for(["USD"], "RUB") == ("USD", False)
    assert display_currency_for(["RUB", "RUB"], "RUB") == ("RUB", True)
    assert display_currency_for([], "inr") == ("INR", True)


def test_currency_service_no_longer_answers_1_for_an_unknown_code():
    assert currency_service.get_rate("ZZZ") is None
    assert currency_service.get_rate("") is None
    assert currency_service.get_rate("usd") == 1.0
    assert currency_service.convert(100.0, "ZZZ", "USD") is None


def test_a_text_symbol_is_never_a_dollar_sign_for_an_unlisted_currency():
    assert format_currency_amount(5000.0, "RUB") == "RUB 5,000.00"


# --------------------------------------------------------------------------- metrics computed in the listing's own currency


def _hist(price, days_ago, currency="RUB"):
    return SimpleNamespace(price=price, currency=currency, data_source=DataSource.SCRAPED_LIVE,
                           recorded_at=datetime.now(timezone.utc) - timedelta(days=days_ago))


def test_deal_metrics_for_a_listing_without_a_rate_are_in_its_own_currency():
    from app.services.deal_metrics import compute_listing_deal_metrics

    histories = [_hist(1300, 30), _hist(1200, 15), _hist(1100, 9), _hist(5, 12, currency="USD")]   # the USD reading cannot be compared
    metrics = compute_listing_deal_metrics(current_price=1000.0, original_price=1500.0, currency="RUB", price_histories=histories, target_currency="USD")
    assert metrics["target_currency_price"] is None            # no converted figure is implied
    assert metrics["metrics_currency"] == "RUB"
    assert metrics["history_readings"] == 3 and metrics["has_enough_history"] is True
    assert metrics["historical_low_90d"] == 1000.0 and metrics["is_all_time_low"] is True
    assert metrics["discount_percent"] == pytest.approx(33.3, abs=0.05)

    converted = compute_listing_deal_metrics(current_price=10.0, original_price=15.0, currency="USD", price_histories=[], target_currency="INR")
    assert converted["metrics_currency"] == "INR" and converted["target_currency_price"] == round(10.0 * EXCHANGE_RATES["INR"], 2)


def test_deal_metrics_skip_history_readings_in_a_currency_without_a_rate():
    from app.services.deal_metrics import compute_listing_deal_metrics

    # a USD listing whose history contains RUB readings (a re-priced listing): those readings must not enter the USD low as 1:1 dollars
    histories = [_hist(90, 30, "RUB"), _hist(80, 15, "RUB"), _hist(70, 9, "RUB"), _hist(60.0, 20, "USD")]
    metrics = compute_listing_deal_metrics(current_price=65.0, original_price=None, currency="USD", price_histories=histories, target_currency="USD")
    assert metrics["history_readings"] == 1
    assert metrics["historical_low_90d"] == 60.0 and metrics["metrics_currency"] == "USD"


def test_discount_authenticity_for_a_listing_without_a_rate():
    from app.services.discount_authenticity import analyze_discount_authenticity

    histories = [_hist(1300, 30), _hist(1250, 20), _hist(1200, 10)]
    res = analyze_discount_authenticity(current_price=1000.0, original_price=1500.0, currency="RUB", price_histories=histories, target_currency="USD")
    assert res["currency"] == "RUB"
    assert res["current_price"] == 1000.0 and res["advertised_original_price"] == 1500.0
    assert res["historical_max_price"] == 1300.0


def test_price_forecast_for_a_listing_without_a_rate():
    from app.services.price_forecast import calculate_price_forecast

    histories = [_hist(1300 - i * 10, 40 - i * 5) for i in range(6)]
    res = calculate_price_forecast(current_price=1000.0, currency="RUB", price_histories=histories, target_currency="USD")
    assert res["currency"] == "RUB" and res["current_price"] == 1000.0
    assert all(1 <= p["price"] <= 1500 for p in res["forecast_points"])        # RUB-sized figures, not dollars


def test_spec_alert_ceiling_cannot_be_checked_without_a_rate():
    from app.services.spec_matcher import evaluate_spec_criteria

    matched, details = evaluate_spec_criteria(criteria={}, title="Gaming laptop 16GB", description="", price=900.0, currency="RUB", target_price=500.0, target_currency="USD")
    assert matched is False and "no exchange rate" in details["reasons"][0]
    # same currency: no rate needed
    matched, details = evaluate_spec_criteria(criteria={}, title="Gaming laptop 16GB", description="", price=400.0, currency="RUB", target_price=500.0, target_currency="RUB")
    assert matched is True and details["normalized_price"] == 400.0
    # no ceiling set: nothing to compare, the listing is not rejected for lack of a rate
    matched, details = evaluate_spec_criteria(criteria={}, title="Gaming laptop 16GB", description="", price=900.0, currency="RUB", target_price=0.0, target_currency="USD")
    assert matched is True and details["normalized_price"] is None


def test_trust_score_skips_the_magnitude_check_without_a_rate():
    from app.services.trust import calculate_url_trust_score

    unknown = calculate_url_trust_score("https://shop.example.ru/p", current_price=90.0, currency="RUB")
    assert any("not checked: no exchange rate for RUB" in r for r in unknown["reasons"])
    assert not any("anomaly" in r for r in unknown["reasons"])           # a RUB 90 price is not judged as "$90" or as an anomaly
    known = calculate_url_trust_score("https://shop.example.com/p", current_price=90.0, currency="USD")
    assert "Price within standard commercial consumer bounds" in known["reasons"]
    assert unknown["trust_score"] == known["trust_score"]


def test_cross_store_arbitrage_ignores_stores_it_cannot_compare():
    from app.services.cross_store_arbitrage import detect_cross_store_arbitrage

    listings = [
        {"store_name": "A", "store_domain": "a.example", "current_price": 100.0, "currency": "USD", "url": "https://a.example/p", "in_stock": True},
        {"store_name": "B", "store_domain": "b.example", "current_price": 140.0, "currency": "USD", "url": "https://b.example/p", "in_stock": True},
        {"store_name": "RU", "store_domain": "c.example.ru", "current_price": 10.0, "currency": "RUB", "url": "https://c.example.ru/p", "in_stock": True},
    ]
    res = detect_cross_store_arbitrage(product_title="Widget", listings=listings, user_currency="USD")
    assert res is not None and res["lowest_price"] == 100.0 and res["lowest_store"] == "A"       # RUB 10 is not "$10, the cheapest"
    assert res["highest_store"] == "B" and res["highest_price"] == 140.0
    assert res["all_opportunities"] and all("RU" not in (pair["cheaper_store"], pair["higher_store"]) for pair in res["all_opportunities"])


def test_purchase_retrospective_ignores_a_listing_it_cannot_compare():
    from app.services.purchase_retrospective import compute_purchase_retrospective

    purchase = SimpleNamespace(id=1, product_id=1, purchase_price=100.0, currency="USD", purchased_at=datetime.now(timezone.utc) - timedelta(days=3),
                               store_name="Shop", notes=None)
    listing = lambda price, cur, name: SimpleNamespace(current_price=price, currency=cur, in_stock=True, url=f"https://{name}.example/p", store=SimpleNamespace(name=name))  # noqa: E731
    product = SimpleNamespace(title="Widget", image_url=None, listings=[listing(300.0, "RUB", "ru"), listing(80.0, "USD", "us")])
    res = compute_purchase_retrospective(purchase, product)
    assert res["lowest_store_name"] == "us" and res["current_lowest_price"] == 80.0       # RUB 300 was not counted as $300 or as the lowest
    only_rub = compute_purchase_retrospective(purchase, SimpleNamespace(title="Widget", image_url=None, listings=[listing(30.0, "RUB", "ru")]))
    assert only_rub["lowest_store_name"] == "N/A"                  # nothing comparable: the purchase price is the baseline, not "$30"


def test_bundle_pricing_shows_an_unconvertible_listing_natively():
    from app.services.bundle_optimizer import compute_bundle_pricing

    def listing(price, cur, domain):
        return SimpleNamespace(id=hash(domain) % 1000, current_price=price, original_price=None, currency=cur, in_stock=True, url=f"https://{domain}/p",
                               store=SimpleNamespace(name=domain, domain=domain, tier=SimpleNamespace(value="tier_b")))

    def group_with(*listings):
        product = SimpleNamespace(id=1, title="Widget", brand=None, category="General", image_url=None, listings=list(listings))
        item = SimpleNamespace(id=1, product_id=1, product=product, quantity=1, notes=None)
        return SimpleNamespace(id=1, name="G", slug="g", description=None, icon=None, color=None, items=[item], target_budget=None)

    mixed = compute_bundle_pricing(group_with(listing(5000.0, "RUB", "ru.example"), listing(60.0, "USD", "us.example")), "USD")
    row = mixed["items"][0]
    assert row["unit_price"] == 60.0 and row["best_store_domain"] == "us.example"      # not "5,000 dollars"
    assert row["unconverted_listings"] == [{"store_name": "ru.example", "store_domain": "ru.example", "url": "https://ru.example/p", "native_price": 5000.0, "native_currency": "RUB"}]

    only_rub = compute_bundle_pricing(group_with(listing(5000.0, "RUB", "ru.example")), "USD")      # must not raise on an empty converted list
    assert only_rub["items"][0]["unit_price"] == 0.0 and only_rub["items"][0]["unconverted_listings"][0]["native_price"] == 5000.0


def test_geo_arbitrage_never_presents_usd_amounts_under_an_unknown_currency():
    from app.services.geo_arbitrage import calculate_geo_arbitrage, unavailable_geo_arbitrage

    res = calculate_geo_arbitrage(product_title="Camera", base_price_usd=1000.0, user_currency="ZZZ", category="Cameras")
    assert res["user_currency"] == "USD" and res["local_baseline_cost"] == 1000.0
    ok = calculate_geo_arbitrage(product_title="Camera", base_price_usd=1000.0, user_currency="INR", category="Cameras")
    assert ok["user_currency"] == "INR" and ok["local_baseline_cost"] == round(1000.0 * EXCHANGE_RATES["INR"], 2)
    na = unavailable_geo_arbitrage("RUB", "no rate")
    assert na["has_arbitrage"] is False and na["markets"] == [] and na["local_baseline_cost"] is None and na["actionable_insight"] == "no rate"


def test_deals_csv_exports_the_native_price_when_there_is_no_converted_one():
    import csv
    import io

    from app.services.exporter import generate_deals_csv

    deals = [
        {"product_id": 1, "product_title": "RUB item", "store_name": "Ru", "converted_price": None, "converted_original_price": None,
         "native_price": 5000.0, "native_original_price": 6500.0, "native_currency": "RUB", "display_currency": "USD", "discount_percent": 23.1},
        {"product_id": 2, "product_title": "USD item", "store_name": "Us", "converted_price": 60.0, "converted_original_price": 80.0,
         "native_price": 60.0, "native_original_price": 80.0, "native_currency": "USD", "display_currency": "USD", "discount_percent": 25.0},
    ]
    rows = list(csv.DictReader(io.StringIO(generate_deals_csv(deals))))
    assert (rows[0]["Price"], rows[0]["Original Price"], rows[0]["Currency"]) == ("5000.0", "6500.0", "RUB")
    assert (rows[1]["Price"], rows[1]["Original Price"], rows[1]["Currency"]) == ("60.0", "80.0", "USD")


# --------------------------------------------------------------------------- JSON-LD offers (the extraction path)


def test_cheapest_offer_never_ranks_an_unknown_rate_as_one_dollar():
    from app.scraper.jsonld_extractor import _cheapest_offer

    def offer(price, cur):
        return {"price": price, "currency": cur, "norm_usd": convert_currency(price, cur, "USD")}

    # one currency: ranked by its own prices, no rate involved
    assert _cheapest_offer([offer(562.99, "RUB"), offer(425.99, "RUB")])["price"] == 425.99
    # RUB 3 used to count as "$3" and beat USD 5; with no rate it cannot be shown to be cheaper
    assert _cheapest_offer([offer(3.0, "RUB"), offer(5.0, "USD")])["currency"] == "USD"
    # known rates still rank in USD
    assert _cheapest_offer([offer(8.0, "EUR"), offer(9.0, "USD")])["currency"] == "EUR"       # EUR 8 is about USD 8.65
    assert _cheapest_offer([offer(10.0, "EUR"), offer(9.0, "USD")])["currency"] == "USD"      # EUR 10 is about USD 10.81
    # nothing can be ranked: the page's first offer, not a guess
    assert _cheapest_offer([offer(3.0, "RUB"), offer(5.0, "ZZZ")])["currency"] == "RUB"


def _gog_html(keep_currencies=None):
    """The recorded gog.com product page's JSON-LD (real offers, trimmed to eight regions), optionally cut down to some currencies."""
    html = (FIXTURES / "gog_multicurrency_offers.html").read_text(encoding="utf-8")
    if keep_currencies is None:
        return html
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    data = json.loads(block.group(1))
    data["offers"] = [o for o in data["offers"] if o["priceCurrency"] in keep_currencies]
    return html.replace(block.group(1), json.dumps(data, ensure_ascii=False))


def test_a_page_with_offers_in_a_currency_without_a_rate_still_extracts():
    from app.scraper.cascade import ScraperCascade

    url = "https://www.gog.com/de/game/1000xresist"
    cascade = ScraperCascade()
    # gog.com lists one offer per region: RUB, KZT, ZAR, USD, EUR, AED. ZAR 111 is the cheapest of the ones that can be ranked.
    data, _layer = cascade.extract_from_rendered_html(_gog_html(), url)
    assert data is not None and (data.price, data.currency) == (111.0, "ZAR")
    # only RUB offers: the cheapest by its own price, still labelled RUB (no conversion happens, nothing crashes)
    data, _layer = cascade.extract_from_rendered_html(_gog_html({"RUB"}), url)
    assert data is not None and (data.price, data.currency) == (425.99, "RUB")


# --------------------------------------------------------------------------- API: a RUB listing next to a USD one


@pytest_asyncio.fixture
async def rub_and_usd_products(db_session):
    """Product 1 is sold only in RUB; product 2 in RUB and USD. Real tables in the isolated test database."""
    from app.models.price_history import PriceHistory
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct

    ru = Store(name="Ru Shop", domain="ru-shop.example", slug="ru-shop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED)
    us = Store(name="Us Shop", domain="us-shop.example", slug="us-shop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED)
    only_rub = Product(title="Ruble Widget", canonical_slug="ruble-widget")
    both = Product(title="Mixed Widget", canonical_slug="mixed-widget")
    db_session.add_all([ru, us, only_rub, both])
    await db_session.flush()

    def listing(product, store, price, original, currency):
        return StoreProduct(product_id=product.id, store_id=store.id, url=f"https://{store.domain}/{product.canonical_slug}", current_price=price,
                            original_price=original, currency=currency, in_stock=True, last_scraped_at=datetime.now(timezone.utc))

    a = listing(only_rub, ru, 5000.0, 6500.0, "RUB")
    b = listing(both, ru, 5000.0, 6500.0, "RUB")
    c = listing(both, us, 60.0, 80.0, "USD")
    db_session.add_all([a, b, c])
    await db_session.flush()
    for days, price in ((30, 5600.0), (15, 5300.0), (9, 5100.0)):
        for sp in (a, b):
            db_session.add(PriceHistory(store_product_id=sp.id, price=price, currency="RUB", recorded_at=datetime.now(timezone.utc) - timedelta(days=days)))
    await db_session.commit()
    return SimpleNamespace(only_rub=only_rub.id, both=both.id)


@pytest.mark.asyncio
async def test_catalog_lists_a_rub_only_product_at_its_own_price(client, rub_and_usd_products):
    res = await client.get("/api/v1/products/", params={"currency": "USD"})
    assert res.status_code == 200
    rows = {p["id"]: p for p in res.json()["products"]}
    rub = rows[rub_and_usd_products.only_rub]
    assert rub["best_price"] is None                                  # nothing converted
    assert (rub["native_price"], rub["native_currency"]) == (5000.0, "RUB")
    assert rub["formatted_best_price"] == "RUB 5,000.00"             # the text carries its own currency
    assert rub["price_history_preview"] == []                        # RUB readings are not plotted as dollars
    mixed = rows[rub_and_usd_products.both]
    assert mixed["best_price"] == 60.0 and mixed["native_currency"] == "USD"      # RUB 5,000 was not "cheaper than $60" or "$5,000"


@pytest.mark.asyncio
async def test_product_detail_converts_what_it_can_and_keeps_the_rest_native(client, rub_and_usd_products):
    res = await client.get(f"/api/v1/products/{rub_and_usd_products.only_rub}", params={"currency": "USD"})
    assert res.status_code == 200
    body = res.json()
    only = body["listings"][0]
    assert only["converted_price"] is None and (only["native_price"], only["native_currency"]) == (5000.0, "RUB")
    assert body["best_price"] is None and body["in_stock"] is True       # still in stock: priced listings count even when unconverted
    assert (body["native_best_price"], body["native_best_currency"], body["formatted_best_price"]) == (5000.0, "RUB", "RUB 5,000.00")
    assert all(h["converted_price"] is None and h["currency"] == "RUB" for h in body["price_history"])

    same = (await client.get(f"/api/v1/products/{rub_and_usd_products.only_rub}", params={"currency": "RUB"})).json()
    assert same["listings"][0]["converted_price"] == 5000.0 and same["best_price"] == 5000.0

    mixed = (await client.get(f"/api/v1/products/{rub_and_usd_products.both}", params={"currency": "USD"})).json()
    by_currency = {l["native_currency"]: l for l in mixed["listings"]}
    assert by_currency["RUB"]["converted_price"] is None and by_currency["USD"]["converted_price"] == 60.0
    assert mixed["best_price"] == 60.0 and mixed["native_best_price"] is None


@pytest.mark.asyncio
async def test_search_ranks_only_what_converts(client, rub_and_usd_products):
    res = await client.get("/api/v1/search", params={"q": "Widget", "sort": "price_asc"})
    assert res.status_code == 200
    rows = {p["id"]: p for p in res.json()}
    mixed, rub = rows[rub_and_usd_products.both], rows[rub_and_usd_products.only_rub]
    assert (mixed["best_price"], mixed["currency"]) == (60.0, "USD")
    assert (rub["best_price"], rub["currency"]) == (5000.0, "RUB")
    assert rub["converted_best_price"] is None and rub["converted_formatted"] == "RUB 5,000.00"      # not "$0.00" or "$5,000.00"
    # a USD price filter cannot be satisfied by a price that has no USD value
    filtered = (await client.get("/api/v1/search", params={"q": "Widget", "max_price": 100000})).json()
    assert {p["id"] for p in filtered} == {rub_and_usd_products.both}


@pytest.mark.asyncio
async def test_deals_and_feeds_show_the_native_price(client, rub_and_usd_products):
    res = await client.get("/api/v1/deals/", params={"currency": "USD"})
    assert res.status_code == 200
    deals = [d for d in res.json()["deals"] if d["native_currency"] == "RUB"]
    assert deals and all(d["converted_price"] is None and d["native_price"] == 5000.0 for d in deals)

    xml = await client.get("/api/v1/deals/feed.xml", params={"currency": "USD"})
    assert xml.status_code == 200 and "RUB 5000.00" in xml.text and "USD 5000" not in xml.text
    feed = (await client.get("/api/v1/deals/feed.json", params={"currency": "USD"})).json()
    assert any("RUB 5000.00" in item["title"] for item in feed["items"])


@pytest.mark.asyncio
async def test_compare_leaves_an_unconvertible_price_unconverted(client, rub_and_usd_products):
    res = await client.get("/api/v1/compare/", params={"ids": f"{rub_and_usd_products.only_rub},{rub_and_usd_products.both}", "currency": "USD"})
    assert res.status_code == 200
    rows = {c["id"]: c for c in res.json()["comparison"]}
    assert rows[rub_and_usd_products.only_rub]["best_price"] is None
    assert rows[rub_and_usd_products.both]["best_price"] == 60.0
    rub_listing = rows[rub_and_usd_products.only_rub]["listings"][0]
    assert rub_listing["converted_price"] is None and (rub_listing["native_price"], rub_listing["native_currency"]) == (5000.0, "RUB")


@pytest.mark.asyncio
async def test_intelligence_for_a_rub_only_product_is_in_rubles(client, rub_and_usd_products):
    res = await client.get(f"/api/v1/intelligence/{rub_and_usd_products.only_rub}/suite", params={"currency": "USD"})
    assert res.status_code == 200
    body = res.json()
    assert body["currency"] == "RUB" and body["requested_currency"] == "USD"
    assert "No exchange rate" in body["currency_note"]
    assert body["price_forecast"]["currency"] == "RUB" and body["price_forecast"]["current_price"] == 5000.0
    assert body["discount_authenticity"]["currency"] == "RUB"
    assert body["geo_arbitrage"]["has_arbitrage"] is False and body["geo_arbitrage"]["markets"] == []     # the model needs a USD price
    assert body["unconverted_listings"] == []

    forecast = (await client.get(f"/api/v1/intelligence/{rub_and_usd_products.only_rub}/forecast", params={"currency": "USD"})).json()
    assert forecast["currency"] == "RUB" and forecast["current_price"] == 5000.0
    variants = await client.get(f"/api/v1/intelligence/{rub_and_usd_products.only_rub}/variants", params={"currency": "USD"})
    assert variants.status_code == 200


@pytest.mark.asyncio
async def test_intelligence_for_a_mixed_product_lists_the_unconverted_store(client, rub_and_usd_products):
    res = await client.get(f"/api/v1/intelligence/{rub_and_usd_products.both}/suite", params={"currency": "USD"})
    assert res.status_code == 200
    body = res.json()
    assert body["currency"] == "USD" and body["currency_note"] is None
    assert [(l["native_price"], l["native_currency"]) for l in body["unconverted_listings"]] == [(5000.0, "RUB")]
    assert body["price_forecast"]["current_price"] == 60.0                    # the USD listing, not "5,000 dollars"


# --------------------------------------------------------------------------- scheduler: alerts


@pytest_asyncio.fixture
async def rub_listing_with_alerts():
    """One RUB listing at 1,000 and two active alerts: a USD target of 1,000 and a RUB target of 1,000."""
    from app.core.database import AsyncSessionLocal, engine
    from app.models.alert import PriceAlert
    from app.models.base import Base
    from app.models.price_history import PriceHistory
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.user import User

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        store = Store(name="Ru Shop", domain="ru-shop.example", slug="ru-shop", country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED)
        product = Product(title="Ruble Widget", canonical_slug="ruble-widget")
        usd_user = User(email="usd-alert@example.com", hashed_password="x", full_name="Usd Alerts")
        rub_user = User(email="rub-alert@example.com", hashed_password="x", full_name="Rub Alerts")
        session.add_all([store, product, usd_user, rub_user])
        await session.flush()
        listing = StoreProduct(product_id=product.id, store_id=store.id, url="https://ru-shop.example/widget", current_price=1000.0, currency="RUB",
                               in_stock=True, last_scraped_at=None)
        session.add(listing)
        await session.flush()
        session.add(PriceHistory(store_product_id=listing.id, price=1000.0, currency="RUB"))
        session.add(PriceAlert(user_id=usd_user.id, product_id=product.id, target_price=1000.0, currency="USD"))
        session.add(PriceAlert(user_id=rub_user.id, product_id=product.id, target_price=1000.0, currency="RUB"))
        await session.commit()
        ids = (product.id, listing.id)

    yield ids

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_a_rub_price_does_not_hit_a_usd_target_but_does_hit_a_rub_one(rub_listing_with_alerts, monkeypatch):
    import app.services.scheduler as scheduler
    from app.core.database import AsyncSessionLocal
    from app.models.alert import PriceAlert
    from app.models.store_product import StoreProduct
    from app.scraper import polite_scraper
    from app.scraper.base_parser import ScrapedData
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications
    from app.services.email import email_service
    from sqlalchemy import select

    product_id, listing_id = rub_listing_with_alerts

    async def fake_slot(_domain):
        return None

    async def fake_scrape(_url):
        # a 1 % move: below the drop-percentage threshold, so only the price TARGET can trigger an alert
        return ScrapedData(title="Ruble Widget", price=990.0, currency="RUB", in_stock=True), "L1_HTTPX"

    emails, toasts = [], []
    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: toasts.append(kw) or {"alert_fired": True})
    monkeypatch.setattr(email_service, "send_price_alert_email", lambda **kw: emails.append(kw))

    await scheduler.check_single_product(product_id)

    async with AsyncSessionLocal() as session:
        listing = await session.get(StoreProduct, listing_id)
        alerts = {a.currency: a for a in (await session.execute(select(PriceAlert))).scalars().all()}
    assert listing.current_price == 990.0                                   # the check completed (a crash in the alert code is swallowed by the scheduler)
    assert alerts["USD"].last_triggered_at is None                          # RUB 990 is not "990 dollars <= 1,000 dollars"
    assert alerts["RUB"].last_triggered_at is not None                      # same currency needs no rate: 990 <= 1,000
    assert [e["to_email"] for e in emails] == ["rub-alert@example.com"]
    assert len(toasts) == 1 and toasts[0]["currency_code"] == "RUB"
    assert toasts[0]["target_price"] == 1000.0                              # only the target that can be expressed in RUB is passed on
