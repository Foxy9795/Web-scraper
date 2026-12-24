from datetime import datetime, timezone

from app.services import arrivals_sweep as sweep
from app.services.arrivals_categories import classify, valid


def test_classify_uses_the_stores_own_words_and_never_guesses():
    assert classify("Air Force 1 Sneakers", "Footwear") == "fashion"
    assert classify("Eau De Toilette", "") == "beauty"
    assert classify("Hogwarts Castle", "LEGO") == "toys"
    assert classify("Gold Ring", "", ["Jewelry"]) == "jewellery"
    assert classify("WYLDER BROWN LEATHER", "", []) is None          # nothing names a category: none, not a guess
    assert valid(["fashion", "bogus", "pets"]) == ["fashion", "pets"]


def test_shopify_parse_keeps_type_tags_and_category():
    payload = {"products": [{"handle": "boot", "title": "Wylder Boot", "product_type": "Boots", "vendor": "Steve Madden", "tags": ["shoes", "new"],
                             "published_at": "2026-10-20T00:00:00Z", "images": [{"src": "https://x/img.jpg"}],
                             "variants": [{"price": "29.99", "compare_at_price": "139.95", "available": True}]}]}
    it = sweep.parse_shopify("shop.example", payload, "USD")[0]
    assert it["category"] == "fashion" and it["product_type"] == "Boots" and it["compare_at"] == 139.95


def test_woo_parse_keeps_the_stores_rating_when_it_has_reviews():
    payload = [{"permalink": "https://w.example/p/1", "name": "Black Mug", "prices": {"price": "1200", "regular_price": "1500", "currency_code": "INR", "currency_minor_unit": 2},
                "average_rating": "4.50", "review_count": 12, "categories": [{"name": "Kitchen"}], "images": [], "is_in_stock": True}]
    it = sweep.parse_woocommerce("w.example", payload)[0]
    assert it["rating"] == 4.5 and it["review_count"] == 12 and it["category"] == "home"
    none = sweep.parse_woocommerce("w.example", [{**payload[0], "average_rating": "0", "review_count": 0}])[0]
    assert none["rating"] is None and none["review_count"] is None


def test_feed_boosts_chosen_interests_and_shows_more_of_them(monkeypatch):
    recent = datetime.now(timezone.utc).isoformat()
    items = {}
    for n in range(10):
        items[f"https://s{n}.example/p/{n}"] = {"title": f"Thing {n}", "url": f"https://s{n}.example/p/{n}", "store_domain": f"s{n}.example", "price": 10.0, "compare_at": 20.0 if n < 5 else None,
                                              "currency": "USD", "in_stock": True, "history": [], "category": "fashion" if n >= 5 else "toys", "first_seen": recent}
    monkeypatch.setattr(sweep, "_load", lambda: {"items": items, "stores": {}})
    plain = sweep.top_feed(set(), 6)
    assert len(plain) == 6
    liked = sweep.top_feed(set(), 12, interests=["fashion"])
    assert len(liked) > 6 and [i["category"] for i in liked][:5] == ["fashion"] * 5


import pytest


@pytest.mark.asyncio
async def test_interests_are_saved_on_the_account_and_unknown_ids_dropped(client, auth_headers):
    first = (await client.get("/api/v1/settings", headers=auth_headers)).json()
    assert first["interests"] is None                       # never asked
    done = await client.patch("/api/v1/settings", headers=auth_headers, json={"interests": ["fashion", "nonsense", "toys"]})
    assert done.status_code == 200 and done.json()["interests"] == ["fashion", "toys"]
    assert (await client.get("/api/v1/settings", headers=auth_headers)).json()["interests"] == ["fashion", "toys"]
    none = await client.patch("/api/v1/settings", headers=auth_headers, json={"interests": []})
    assert none.json()["interests"] == []                    # asked, chose nothing


def test_an_absurd_was_price_gives_no_discount(monkeypatch):
    item = {"title": "Sneaker", "url": "https://s.example/p/1", "store_domain": "s.example", "price": 104100.0, "compare_at": 15731000.0, "currency": "INR",
            "in_stock": True, "history": [], "first_seen": datetime.now(timezone.utc).isoformat()}
    monkeypatch.setattr(sweep, "_load", lambda: {"items": {item["url"]: item}, "stores": {}})
    got = sweep.top_feed(set(), 6)[0]
    assert got["discount_percent"] is None and got["reason"] == "newly published"
    assert sweep.score_item(item) < 20
