"""Price provenance witness (scraper/provenance.py): evidence of where the page spells out the accepted price."""
import json

import pytest
from sqlalchemy import select

from app.models.store_product import StoreProduct
from app.scraper.base_parser import ScrapedData
from app.scraper.provenance import (
    build_price_witness, document_sha256, verify_witness, witness_from_json, witness_to_json,
)
from app.services.product_ingestion import ProductIngestionService

HTML = (
    '<html><head><meta property="product:price:amount" content="1396.95"></head><body>'
    '<span class="old">Was $1,499.00</span><span class="now">Now $1,396.95</span>'
    '<p>Related: $13.96 accessory, item 21396.95x</p></body></html>'
)


def test_witness_points_at_the_exact_characters():
    w = build_price_witness(HTML, 1396.95, "USD")
    assert w is not None
    assert HTML[w["char_offset"]:w["char_offset"] + len(w["matched_text"])] == w["matched_text"]
    assert w["matched_text"] in ("1396.95", "1,396.95")
    assert w["document_sha256"] == document_sha256(HTML)
    assert w["near_price_label"] is True
    assert w["matched_text"] in w["context"]


def test_witness_does_not_match_inside_a_longer_number():
    # 1396.95 only occurs inside "21396.95x" here: that is a different number, so there is no witness
    assert build_price_witness("<p>item 21396.95x</p>", 1396.95) is None
    assert build_price_witness("<p>$149.995</p>", 49.99) is None


def test_witness_whole_price_and_trailing_zero_forms():
    assert build_price_witness('<b>Price: 1,299</b>', 1299.0)["matched_text"] == "1,299"
    assert build_price_witness('<b>$12.5</b>', 12.50)["matched_text"] == "12.5"


def test_unlocatable_price_gets_no_witness_not_a_guess():
    assert build_price_witness("<p>Call us for a quote</p>", 49.99) is None
    assert build_price_witness("", 49.99) is None
    assert build_price_witness(HTML, None) is None
    assert build_price_witness(HTML, 0) is None


def test_verify_detects_a_changed_document():
    w = build_price_witness(HTML, 1396.95)
    assert verify_witness(HTML, w) is True
    assert verify_witness(HTML.replace("1,396.95", "1,296.95"), w) is False
    assert verify_witness(None, w) is False
    assert verify_witness(HTML, {"document_sha256": "x"}) is False


def test_json_round_trip_and_garbage():
    w = build_price_witness(HTML, 1396.95)
    assert witness_from_json(witness_to_json(w)) == w
    assert witness_to_json(None) is None
    assert witness_from_json("not json") is None
    assert witness_from_json("[1, 2]") is None


def test_scraped_data_carries_witness_in_to_dict():
    d = ScrapedData(title="Item", price=10.0, price_witness={"char_offset": 3}).to_dict()
    assert d["price_witness"] == {"char_offset": 3}
    assert ScrapedData(title="Item", price=10.0).to_dict()["price_witness"] is None


@pytest.mark.asyncio
async def test_ingestion_persists_the_witness(db_session):
    w = build_price_witness(HTML, 1396.95, "USD")
    data = ScrapedData(title="Nikon Z5 body", price=1396.95, currency="USD", price_witness=w, in_stock_known=True)
    url = "https://witness-shop.example/products/nikon-z5"
    await ProductIngestionService.persist_scraped(db_session, url, "witness-shop.example", data, "L1_HTTPX")
    row = (await db_session.execute(select(StoreProduct).where(StoreProduct.url.like("%witness-shop.example%")))).scalars().first()
    assert row is not None
    assert json.loads(row.price_witness)["document_sha256"] == w["document_sha256"]
