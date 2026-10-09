"""Offer extras: volume tiers, minimum order quantity, price-hidden-until-cart, only where the page says so."""
import json

from app.scraper.offer_extras import extract_offer_extras

PAD = "<!-- padding -->" * 10


def _page(body):
    return f"<html><head></head><body>{PAD}{body}</body></html>"


def test_tier_table_with_ranges_and_open_ended_top_tier():
    html = _page("""<table><tr><th>Quantity</th><th>Price per unit</th></tr>
      <tr><td>1-4</td><td>$49.99</td></tr><tr><td>5-9</td><td>$44.99</td></tr><tr><td>10+</td><td>$39.99</td></tr></table>""")
    tiers = extract_offer_extras(html)["volume_tiers"]
    assert [(t["min_quantity"], t["max_quantity"], t["unit_price"]) for t in tiers] == [(1, 4, 49.99), (5, 9, 44.99), (10, None, 39.99)]


def test_json_ld_eligible_quantity_tiers():
    ld = {"@type": "Product", "offers": [{"@type": "Offer", "price": "20.00", "eligibleQuantity": {"minValue": 1, "maxValue": 9}},
                                         {"@type": "Offer", "price": "17.50", "eligibleQuantity": {"minValue": 10}}]}
    html = _page(f'<script type="application/ld+json">{json.dumps(ld)}</script>')
    assert [(t["min_quantity"], t["unit_price"]) for t in extract_offer_extras(html)["volume_tiers"]] == [(1, 20.0), (10, 17.5)]


def test_class_marked_tier_block():
    html = _page('<ul class="bulk-pricing"><li>2-5 units: $9.00</li><li>6-11 units: $8.50</li><li>12+ units: $8.00</li></ul>')
    assert [(t["min_quantity"], t["unit_price"]) for t in extract_offer_extras(html)["volume_tiers"]] == [(2, 9.0), (6, 8.5), (12, 8.0)]


def test_tiers_that_raise_the_price_or_a_single_tier_are_discarded():
    rising = _page("<table><tr><th>Qty</th><th>Price</th></tr><tr><td>1-4</td><td>$10</td></tr><tr><td>5+</td><td>$12</td></tr><tr><td>20+</td><td>$13</td></tr></table>")
    assert extract_offer_extras(rising)["volume_tiers"] == []
    single = _page('<ul class="bulk-pricing"><li>10+ units: $8.00</li></ul>')
    assert extract_offer_extras(single)["volume_tiers"] == []


def test_loose_sentences_are_never_parsed_into_tiers():
    html = _page("<p>Buy 2-3 items and save! Pay $5 less. Orders of 10+ ship free. Price $19.99</p>")
    assert extract_offer_extras(html)["volume_tiers"] == []


def test_price_hidden_until_cart_and_minimum_order():
    out = extract_offer_extras(_page("<div class='buy'>Add to Cart to see price</div><p>Minimum order quantity: 12</p>"))
    assert out["price_hidden_until_cart"] == "add to cart to see price" and out["min_order_quantity"] == 12


def test_hidden_templates_and_scripts_do_not_count():
    html = _page("<script>var t='see price in cart';</script><template>call for price</template><div hidden>login to see price</div><p>Plain product, $10</p>")
    out = extract_offer_extras(html)
    assert out["price_hidden_until_cart"] is None and out["min_order_quantity"] is None


def test_a_plain_page_and_empty_input_give_empty_extras():
    empty = {"volume_tiers": [], "min_order_quantity": None, "price_hidden_until_cart": None}
    assert extract_offer_extras(_page("<h1>Mug</h1><p>$12.00</p>")) == empty
    assert extract_offer_extras("") == empty
    assert extract_offer_extras(_page("<p>Minimum order quantity: 1</p>"))["min_order_quantity"] is None
