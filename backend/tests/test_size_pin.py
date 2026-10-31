"""Size-aware tracking: a sized product's price belongs to the size selected on the page."""
import pytest

from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.services import variant_pin


def test_norm_size_compares_the_same_size_written_differently():
    assert variant_pin.norm_size("US 9.5") == variant_pin.norm_size(" 9.5 ") == "9.5"
    assert variant_pin.norm_size("") is None and variant_pin.norm_size(None) is None


def test_first_reading_pins_the_selected_size_and_another_size_is_held():
    pinned = variant_pin.with_pin(None, "Golf Le Fleur X Gianno Low", "https://x.example/p/1", "4.5")
    pin = variant_pin.read_pin(pinned)
    assert pin["size"] == "4.5" and "size 4.5" in variant_pin.label(pin)
    assert variant_pin.verdict(pin, "Golf Le Fleur X Gianno Low", "https://x.example/p/1", "4.5")[0] == "confirmed"
    state, why = variant_pin.verdict(pin, "Golf Le Fleur X Gianno Low", "https://x.example/p/1", "9.5")
    assert state == "mismatch" and "9.5" in why and "4.5" in why
    # a server read states no selected size: nothing to compare, nothing held
    assert variant_pin.verdict(pin, "Golf Le Fleur X Gianno Low", "https://x.example/p/1", None)[0] == "confirmed"


def test_size_options_are_cleaned_and_survive_a_fresh_snapshot():
    j = variant_pin.set_size_options(None, [{"label": "3"}, "4.5", "4.5", "x\x00y", {"label": ""}])
    assert variant_pin.read_sizes(j)[0] == ["3", "4.5", "xy"]
    j = variant_pin.set_pinned_size(j, "4.5")
    fresh = variant_pin.carry_pin('{"variants": []}', j)
    assert variant_pin.read_sizes(fresh) == (["3", "4.5", "xy"], "4.5")
    assert variant_pin.read_sizes(variant_pin.set_pinned_size(fresh, None))[1] is None


@pytest.mark.asyncio
async def test_patch_variant_pin_sets_the_size_on_every_listing_and_clears_the_held_note(client, db_session, auth_headers):
    store = Store(name="Shoe Store", domain="shoes.example.com", slug="shoes")
    product = Product(title="Sneaker", canonical_slug="sneaker")
    db_session.add_all([store, product])
    await db_session.flush()
    held = variant_pin.set_status(variant_pin.with_pin(None, "Sneaker", "https://shoes.example.com/p", "4.5"), "mismatch", "x")
    db_session.add(StoreProduct(product_id=product.id, store_id=store.id, url="https://shoes.example.com/p", variants_json=held, scrape_error="Variant changed: x. The price of the tracked variant is kept."))
    await db_session.commit()
    resp = await client.patch(f"/api/v1/products/{product.id}/variant-pin", headers=auth_headers, json={"size": "US 9.5"})
    assert resp.status_code == 200 and resp.json()["pinned_size"] == "9.5"
    row = (await db_session.execute(StoreProduct.__table__.select().where(StoreProduct.product_id == product.id))).first()
    assert variant_pin.read_sizes(row.variants_json)[1] == "9.5" and row.scrape_error is None
    assert (await client.patch("/api/v1/products/999999/variant-pin", headers=auth_headers, json={"size": "1"})).status_code == 404
