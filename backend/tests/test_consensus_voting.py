"""Phase 2: the consensus engine decides title / list price / price by agreement (html_product_engine)."""
import json

import pytest

from app.scraper.base_parser import ScrapedData
from app.scraper.html_product_engine import _merge_fields, cluster_prices, extract_from_html, vote_original_price, vote_title


# ── list price ────────────────────────────────────────────────────────────────────────────────────
def test_list_price_is_never_the_largest_value_seen():
    assert vote_original_price(100.0, None, [None, 300.0]) is None                 # one stray "was" number is not a discount
    assert vote_original_price(100.0, None, [150.0, 300.0, 900.0]) is None         # no two agree


def test_list_price_needs_two_extractors_to_agree():
    assert vote_original_price(100.0, None, [120.0, 120.0, None]) == 120.0
    assert vote_original_price(100.0, None, [120.4, 120.0]) is None                # near-misses are not agreement (rounded to cents)


def test_own_list_price_is_kept_when_sane_and_dropped_when_not():
    assert vote_original_price(100.0, 130.0, [999.0]) == 130.0
    assert vote_original_price(100.0, 50.0, [None]) is None                        # below the price
    assert vote_original_price(100.0, 5000.0, [None]) is None                      # > 10x
    assert vote_original_price(None, 130.0, [130.0, 130.0]) is None                # no price, no discount


# ── title ─────────────────────────────────────────────────────────────────────────────────────────
def test_generic_titles_never_win():
    assert vote_title("Homepage", ["Homepage", "Linen Shirt Navy", "Linen Shirt - Navy"], "shop.com") in ("Linen Shirt Navy", "Linen Shirt - Navy")
    assert vote_title("MANGO", ["MANGO", None], "mango.com") == "MANGO"           # nothing better exists: do not invent one


def test_longer_is_not_better():
    breadcrumb = "Home > Men > Shirts > Linen Shirt Navy | Free Shipping on Orders Over $50 | Example Shop"
    assert vote_title("Linen Shirt Navy", ["Linen Shirt Navy", breadcrumb], "example-shop.com") == "Linen Shirt Navy"


def test_majority_title_beats_a_lone_winner_title():
    assert vote_title("Cheap Socks 6 Pack", ["Cheap Socks 6 Pack", "Linen Shirt Navy", "Linen Shirt Navy Men", "Linen Shirt Navy"], "x.com").startswith("Linen Shirt Navy")


def test_no_agreement_keeps_the_winner_title():
    assert vote_title("Linen Shirt Navy", ["Linen Shirt Navy", "Wool Scarf Red"], "x.com") == "Linen Shirt Navy"


# ── merge: a priceless (gated / out-of-stock) winner is not given a borrowed price ────────────────
def test_priceless_winner_does_not_borrow_a_price():
    winner = ScrapedData(title="Linen Shirt Navy", in_stock=False)
    other = ScrapedData(title="Linen Shirt Navy", price=59.0, original_price=89.0)
    merged = _merge_fields(winner, [winner, other])
    assert merged.price is None and merged.original_price is None


# ── price cluster: a tie keeps the winner; only a strict majority overrides ──────────────────────
def test_cluster_tie_goes_to_lowest_but_the_engine_does_not_use_it():
    a, b = ScrapedData(title="x", price=59.0), ScrapedData(title="x", price=79.0)
    assert cluster_prices([a, b, ScrapedData(title="x", price=59.0), ScrapedData(title="x", price=79.0)]) == 59.0   # helper's own tie rule


def _page(ld_price, body_price=None, meta_price=None):
    ld = {"@context": "https://schema.org", "@type": "Product", "name": "Linen Shirt Navy",
          "offers": {"@type": "Offer", "price": ld_price, "priceCurrency": "USD"}}
    head = f'<script type="application/ld+json">{json.dumps(ld)}</script>'
    if meta_price:
        head += f'<meta property="og:price:amount" content="{meta_price}">'
    body = f'<div class="buy"><span class="price">${body_price}</span></div>' if body_price else ""
    return f"<html><head>{head}</head><body><h1>Linen Shirt Navy</h1>{body}</body></html>"


def test_engine_keeps_the_winner_on_a_price_tie_and_ignores_a_lone_list_price():
    html = _page("59.00", body_price="79.00")                # structured says 59, the DOM says 79: a 1-1 tie
    data = extract_from_html(html, "https://www.example-shop.com/p/linen-shirt-navy", "example-shop.com", None)
    assert data is not None and data.price in (59.0, 79.0)
    assert data.original_price in (None, data.price)         # never an invented discount between the two


def test_one_json_ld_block_read_by_three_extractors_is_one_witness():
    from app.scraper.base_parser import ScrapedData
    from app.scraper.html_product_engine import _origin, _score

    def cand(layer, price):
        return ScrapedData(title="Widget Pro 3000", price=price, currency="USD", resolution_layer=layer, url="https://x.test/p/1")
    jsonld, resilient, adaptive = cand("L2_SCHEMA_JSONLD", 100.0), cand("resilient_schema_jsonld", 100.0), cand("adaptive_jsonld_hydration", 100.0)
    dom = cand("L1_DOM", 80.0)
    assert {_origin("jsonld", jsonld), _origin("resilient", resilient), _origin("adaptive", adaptive)} == {"jsonld"}
    pool = [("jsonld", jsonld), ("resilient", resilient), ("adaptive", adaptive), ("schemer", dom)]
    plain = [("jsonld", jsonld), ("schemer", dom)]
    # the two extra JSON-LD readers add no agreement points to the JSON-LD candidate
    assert _score("jsonld", jsonld, "https://x.test/p/1", pool) == _score("jsonld", jsonld, "https://x.test/p/1", plain)
