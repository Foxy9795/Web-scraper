"""The always-on arrivals sweep (scoring, saving, sitemaps, robots, the six-item feed) and the real-price "your country" reader (Amazon market page parsing)."""
from datetime import datetime, timedelta, timezone

from app.services import arrivals_sweep as sweep


def _item(url, price, compare=None, scarcity=0.0, days=1, store="shop.example"):
    published = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    return {"title": url, "url": url, "store_domain": store, "price": price, "compare_at": compare, "currency": "USD", "in_stock": True,
            "scarcity": scarcity, "published_at": published}


def test_discount_drop_and_scarcity_raise_the_score():
    plain = sweep.score_item(_item("a", 100.0))
    discounted = sweep.score_item(_item("b", 70.0, compare=100.0))
    scarce = sweep.score_item(_item("c", 100.0, scarcity=0.8))
    dropped = _item("d", 80.0)
    dropped["history"] = [["t1", 100.0], ["t2", 80.0]]
    assert discounted > plain and scarce > plain and sweep.score_item(dropped) > discounted - 1


def test_merge_saves_everything_and_keeps_price_history(tmp_path, monkeypatch):
    monkeypatch.setattr(sweep, "_cache", {"items": {}, "stores": {}})
    state = sweep._load()
    assert sweep.merge_items(state, "shop.example", [_item("https://shop.example/products/x", 100.0)]) == 1
    assert sweep.merge_items(state, "shop.example", [_item("https://shop.example/products/x", 90.0)]) == 0
    saved = state["items"]["https://shop.example/products/x"]
    assert [p for _, p in saved["history"]] == [100.0, 90.0]


def test_feed_is_at_most_six_two_per_store_and_skips_tracked(monkeypatch):
    items = {}
    for n in range(20):
        u = f"https://s{n % 4}.example/products/{n}"
        items[u] = {**_item(u, 50.0, compare=100.0 - n, store=f"s{n % 4}.example"), "first_seen": "x", "history": [["x", 50.0]]}
    monkeypatch.setattr(sweep, "_cache", {"items": items, "stores": {}})
    feed = sweep.top_feed({"https://s0.example/products/0"}, limit=50)
    assert len(feed) == 6
    assert all(sum(1 for f in feed if f["store_domain"] == h) <= 2 for h in {f["store_domain"] for f in feed})
    assert "https://s0.example/products/0" not in {f["url"] for f in feed}
    assert feed[0]["reason"] == "49% off"


def test_shopify_parse_uses_available_variants_and_marks_scarcity():
    payload = {"products": [{"handle": "h", "title": "T", "published_at": "2026-10-20T00:00:00Z", "tags": "Limited Edition",
                              "variants": [{"price": "80.00", "compare_at_price": "100.00", "available": True}, {"price": "90.00", "available": False}]}]}
    [it] = sweep.parse_shopify("shop.example", payload, "USD")
    assert it["price"] == 80.0 and it["compare_at"] == 100.0 and it["scarcity"] >= 0.5


def test_amazon_market_page_reads_price_delivery_charge_and_date_from_the_page():
    from app.scraper.market_view import _amount, parse_amazon_market_page
    page = ('<html><body><div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">INR 82,692.41</span></span></div>'
            '<div id="availability"><span>In stock</span></div><div id="deliveryBlockMessage"><div id="mir-layout-DELIVERY_BLOCK">'
            '<span data-csa-c-delivery-price="INR 3,401.11" data-csa-c-delivery-time="Friday, 30 October">x</span></div></div></body></html>')
    facts = parse_amazon_market_page(page, "https://www.amazon.de/dp/B0F4DQYLP5")
    assert facts == {"price": 82692.41, "currency": "INR", "in_stock": True, "delivery_cost": 3401.11, "delivery_text": "Delivery Friday, 30 October"}
    assert _amount("€1.104,83") == {"currency": "EUR", "amount": 1104.83}
    assert parse_amazon_market_page("<html><body>Click the button below to continue shopping</body></html>", "https://www.amazon.com/dp/X") is None


def test_amazon_store_that_cannot_ship_to_the_country_is_reported_as_such():
    from app.scraper.market_view import parse_amazon_market_page
    page = '<html><body><div id="desktop_buybox">This item cannot be shipped to your selected delivery location.</div></body></html>'
    assert parse_amazon_market_page(page, "https://www.amazon.ca/dp/X")["ships_to_country"] is False


def test_sitemap_parsing_reads_index_children_urls_and_lastmod():
    index = "<sitemapindex><sitemap><loc>https://s.example/sitemap-core-category.xml</loc></sitemap><sitemap><loc>https://s.example/sitemap-product.xml</loc></sitemap></sitemapindex>"
    got = sweep.parse_sitemap(index)
    assert got["children"] == ["https://s.example/sitemap-core-category.xml", "https://s.example/sitemap-product.xml"] and got["urls"] == []
    urls = "<urlset><url><loc>https://s.example/p/1</loc><lastmod>2026-10-20</lastmod></url><url><loc>https://s.example/p/2</loc></url></urlset>"
    assert sweep.parse_sitemap(urls)["urls"] == [("https://s.example/p/1", "2026-10-20"), ("https://s.example/p/2", "")]


def test_top_feed_excludes_stale_unrefreshed_items(monkeypatch):
    now = datetime.now(timezone.utc)
    fresh_url = "https://fresh.example/products/1"
    stale_url = "https://stale.example/products/2"
    items = {
        fresh_url: {**_item(fresh_url, 100.0, days=2, store="fresh.example"), "first_seen": now.isoformat(), "last_seen": now.isoformat(), "history": []},
        stale_url: {**_item(stale_url, 11999.0, days=30, store="stale.example"), "first_seen": (now - timedelta(days=30)).isoformat(), "last_seen": (now - timedelta(days=30)).isoformat(), "history": []},
    }
    monkeypatch.setattr(sweep, "_cache", {"items": items, "stores": {}})
    feed = sweep.top_feed(set(), limit=6)
    assert [f["url"] for f in feed] == [fresh_url]
