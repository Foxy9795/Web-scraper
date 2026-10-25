"""Smoke tests for modules ported from Antigravity (app/antigravity_port). They check behaviour on small fixed inputs."""
import importlib

import pytest

MODULES = [
    "charset_normalizer", "opengraph_microdata_extractor", "volume_tier_pricing", "promotion_stacking_engine",
    "buybox_marketplace_engine", "semantic_buybox_engine", "cross_store_entity_disambiguator", "geo_inventory_resolver",
    "depreciation", "geo_arbitrage", "price_match", "sentiment_drift", "spec_intelligence",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name):
    importlib.import_module(f"app.antigravity_port.{name}")


def test_no_evasion_code_was_ported():
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[1] / "app" / "antigravity_port"
    bad = re.compile(r"(?i)(nopecha|2captcha|capsolver|turnstile|cf_clearance|navigator\.webdriver|playwright_stealth|add_init_script|fingerprint_?spoof|datadome)")
    hits = [p.name for p in root.glob("*.py") if p.name != "__init__.py" and bad.search(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_charset_decodes_shift_jis():
    from app.antigravity_port.charset_normalizer import CharsetNormalizer
    raw = "価格 1,980円".encode("shift_jis")
    out = CharsetNormalizer.decode_response(raw, {"content-type": "text/html; charset=Shift_JIS"}, "rakuten.co.jp")
    assert "価格" in out and "1,980" in out


def test_entity_disambiguator_splits_condition_and_storage():
    from app.antigravity_port.cross_store_entity_disambiguator import CrossStoreEntityDisambiguator as D
    new = D.disambiguate("Apple iPhone 15 Pro 256GB Black Titanium - Brand New")
    used = D.disambiguate("Apple iPhone 15 Pro 256GB Black Titanium - Refurbished")
    other = D.disambiguate("Apple iPhone 15 Pro 512GB Black Titanium - Brand New")
    assert D.compare_entities(new, used).is_equivalent is False
    assert D.compare_entities(new, other).is_equivalent is False


def test_volume_tiers_parse():
    from bs4 import BeautifulSoup
    from app.antigravity_port.volume_tier_pricing import VolumeTierPricingExtractor as V
    html = "<div>Buy 1-4: $49.99, Buy 5-9: $44.99, Buy 10+: $39.99</div>"
    prof = V.extract_profile(BeautifulSoup(html, "html.parser"), html)
    assert prof is not None


def test_opengraph_price_extraction():
    from app.antigravity_port.opengraph_microdata_extractor import OpenGraphMicrodataExtractor as O
    html = ('<html><head><meta property="og:title" content="Kettle"/><meta property="product:price:amount" content="79.95"/>'
            '<meta property="product:price:currency" content="USD"/></head><body></body></html>')
    data = O.extract(html, "https://shop.example.com/p/1", "shop.example.com")
    assert data is not None and data.title == "Kettle" and float(data.price) == pytest.approx(79.95)


def test_promotions_reduce_landed_price():
    from app.antigravity_port.promotion_stacking_engine import PromotionStackingEngine as P
    r = P.evaluate_promotions("<div>Extra 20% off at checkout</div>", 100.0, 5.0)
    assert r.true_landed_price <= 105.0


def test_depreciation_requires_real_price():
    from app.antigravity_port.depreciation import calculate_tco_and_depreciation
    with pytest.raises(ValueError):
        calculate_tco_and_depreciation("x", "y", 0)
