import asyncio
import json
from types import SimpleNamespace

import pytest

from app.services import image_resolver as ir
from app.services import product_specs as ps


# ---------------------------------------------------------------- compare values
@pytest.mark.parametrize("a,b,same", [
    ("1 count", "0.1 count", False),            # owner example
    ("800 g", "578 g", False),                  # owner example
    ("800 g", "0.8 kg", True),
    ("1.5 lb", "800 g", False),
    ("2 lbs", "907 g", True),
    ("15.6 in", "39.6 cm", True),
    ("15.6 inches", "40 cm", False),
    ("1 TB", "1000 GB", True),
    ("512 GB", "1 TB", False),
    ("3.2 GHz", "3200 MHz", True),
    ("65 W", "0.065 kW", True),
    ("65 W", "45 W", False),
    ("Windows 10", "Windows 11", False),
    ("Intel Core i7-12700H", "Intel Core i7-12700H", True),
    ("Intel Core i7-12700H", "Intel Core i7-12650H", False),
    ("Black", "black", True),
    ("Stainless Steel", "Stainless steel", True),
    ("Black", "White", False),
    ("approx. 800 g", "800 g", True),
    ("16 GB DDR5", "16 GB DDR4", False),
    ("350 x 240 x 20 mm", "35 x 24 x 2 cm", True),
    ("350 x 240 x 20 mm", "35 x 24 x 3 cm", False),
])
def test_values_equal(a, b, same):
    assert ps._values_equal(a, b) is same


def test_align_marks_same_rows():
    a = [{"name": "Weight", "value": "800 g", "source": "x.com"}, {"name": "Colour", "value": "Black"}, {"name": "Only A", "value": "1"}]
    b = [{"name": "weight", "value": "0.8 kg", "source": "y.com"}, {"name": "Colour", "value": "White"}, {"name": "Only B", "value": "2"}]
    rows = {r["name"]: r for r in ps.align_specs(a, b)}
    assert rows["Weight"]["status"] == "same" and rows["Weight"]["same"] is True
    assert rows["Colour"]["status"] == "different" and rows["Colour"]["same"] is False
    assert rows["Only A"]["status"] == "only_a" and rows["Only B"]["status"] == "only_b"
    summary = ps.compare_summary(list(rows.values()))
    assert summary["same"] == 1 and summary["different"] == 1


def test_merge_fills_gaps_prefers_richest_store_records_source():
    rich = ("rich.com", [("Brand", "Acme"), ("Weight", "800 g"), ("Colour", "Black")])
    poor = ("poor.com", [("Weight", "578 g"), ("Battery", "5000 mAh")])
    merged = ps.merge_store_specs([poor, rich])
    assert merged["weight"]["value"] == "800 g" and merged["weight"]["source"] == "rich.com"
    assert merged["weight"]["alt"] == [{"value": "578 g", "source": "poor.com"}]
    assert merged["battery"]["source"] == "poor.com"          # info only the other store had is kept


def test_stored_specs_no_network(monkeypatch, tmp_path):
    monkeypatch.setattr(ps, "_cache_path", lambda: tmp_path / "specs_cache.json")
    monkeypatch.setattr(ps, "_archive_dir", lambda: tmp_path / "pages")
    (tmp_path / "pages").mkdir()
    html = "<html><body><table><tr><th>Weight</th><td>800 g</td></tr><tr><th>Colour</th><td>Black</td></tr></table></body></html>"
    (tmp_path / "pages" / "a.html").write_text("<!-- source: https://www.shop.com/p/1?x=2 -->\n" + html, encoding="utf-8")

    async def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(ps, "_fetch_html", boom)
    product = SimpleNamespace(id=7, title="Acme Widget", description="", brand="Acme", category=None, mpn=None, gtin=None,
                              listings=[SimpleNamespace(url="https://shop.com/p/1", in_stock=True, current_price=5)])
    out = asyncio.run(ps.get_product_specs(product))
    names = {s["name"]: s for s in out["specs"]}
    assert names["Weight"]["value"] == "800 g" and names["Weight"]["source"] == "shop.com"
    assert out["from_stored"] and not out["needs_fetch"]


# ---------------------------------------------------------------- images
NUT = "https://cdn.example-shop.com/media/catalog/product/whey-protein-nutrition-facts.jpg"
BACK = "https://cdn.example-shop.com/media/catalog/product/whey-protein-back.jpg"
FRONT = "https://cdn.example-shop.com/media/catalog/product/whey-protein-front.jpg"


def test_nutrition_rejected_and_back_ranked_last():
    assert not ir.is_valid_product_image_url(NUT)
    assert ir.is_valid_product_image_url("https://cdn.example-shop.com/media/catalog/product/optimum-nutrition-gold-standard.jpg")
    assert ir.expand_and_prioritize_images([BACK, FRONT])[0] == FRONT


def test_reorder_front_first_and_stored_product():
    urls = [BACK, "https://cdn.example-shop.com/media/catalog/product/whey-protein-barcode.jpg", FRONT]
    assert ir.reorder_front_first(urls)[0] == FRONT
    product = SimpleNamespace(images=json.dumps(urls), image_url=BACK, images_list=urls)
    assert ir.reorder_stored_product_images(product) is True
    assert product.image_url == FRONT and json.loads(product.images)[0] == FRONT
    product.images_list = json.loads(product.images)
    assert ir.reorder_stored_product_images(product) is False


def test_newegg_unnumbered_between_shots_and_spec_card():
    base = "https://c1.neweggimages.com/productimage/nb640/"
    out = ir.expand_and_prioritize_images([base + "14-932-000-01.jpg", base + "14-932-000-V01.jpg", base + "14-932-000-02.jpg"])
    assert out[0].endswith("-02.jpg") and out[-1].endswith("-01.jpg") and "V01" in out[1]


def test_resolve_best_skips_dead_candidate(monkeypatch):
    async def probe(url):
        return False if "front" in url else True
    monkeypatch.setattr(ir, "_probe_image", probe)
    assert asyncio.run(ir.resolve_best_product_image([FRONT, BACK])) == BACK


def test_resolve_best_falls_back_when_inconclusive(monkeypatch):
    async def probe(url):
        return None
    monkeypatch.setattr(ir, "_probe_image", probe)
    assert asyncio.run(ir.resolve_best_product_image([BACK, FRONT])) == FRONT


def test_resolve_best_none_when_all_dead(monkeypatch):
    async def probe(url):
        return False
    monkeypatch.setattr(ir, "_probe_image", probe)
    assert asyncio.run(ir.resolve_best_product_image([FRONT])) is None


def test_fallback_requires_product_match():
    assert ir._fallback_matches_product("https://x.com/acme-xr500-headphones.jpg", "Acme XR500 Wireless Headphones", "Acme")
    assert not ir._fallback_matches_product("https://x.com/random-cat.jpg", "Acme XR500 Wireless Headphones", "Acme")
    assert not ir._fallback_matches_product("https://x.com/acme-xr900.jpg", "Acme XR500 Wireless Headphones", "Acme")
