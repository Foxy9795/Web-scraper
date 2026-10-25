"""The offline saved-page audit flags prices that sit in sponsored blocks, in "from" offers, or against the page's own structured data."""
import hashlib
import importlib.util
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("audit_saved_pages", BACKEND / "scripts" / "audit_saved_pages.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)

REAL = (BACKEND / "tests" / "fixtures" / "html" / "newegg_buybox_2026.html").read_text(encoding="utf-8")

SPONSORED = """<html><body><div class="band"><span>Team Group RAM</span> <b>$279.99</b> <small>Sponsored</small></div>
<h1>AMD Ryzen 7 7800X3D Desktop Processor</h1><div class="buy"><b>$389.00</b></div></body></html>"""


def _ld(price):
    return ('<html><head><script type="application/ld+json">{"@type":"Product","name":"Widget","offers":{"@type":"Offer","price":"%s","priceCurrency":"USD"}}</script></head>'
            '<body><h1>Widget</h1><p>$%s</p></body></html>') % (price, price)


def test_the_real_newegg_page_right_price_is_clean_and_the_other_sellers_offer_is_flagged():
    assert audit.audit_page(REAL, 389.0) == []
    assert audit.audit_page(REAL, 344.99) == ["FROM_PRICE_ONLY"]       # "available for $344.99 from a Top Rated seller" / "17 New from $344.99"


def test_a_price_that_only_appears_in_a_sponsored_block_is_flagged():
    assert audit.audit_page(SPONSORED, 279.99) == ["AD_BLOCK_ONLY"]
    assert audit.audit_page(SPONSORED, 389.0) == []


def test_a_price_that_disagrees_with_the_pages_own_product_data_is_flagged():
    assert audit.audit_page(_ld("49.99"), 49.99) == []
    assert "JSONLD_DISAGREES" in audit.audit_page(_ld("49.99"), 59.99)


def test_priced_structured_data_with_nothing_extracted_is_a_missed_price_and_a_page_without_it_is_not():
    assert audit.audit_page(_ld("49.99"), None) == ["MISSED_PRICE"]
    assert audit.audit_page("<html><body><h1>Shirts</h1></body></html>", None) == []


def test_run_pages_are_found_by_their_address_hash(tmp_path):
    url = "https://shop.example.com/p/widget"
    (tmp_path / "run.jsonl").write_text(json.dumps({"domain": "shop.example.com", "pages": [{"url": url, "price": 49.99}, {"url": "https://shop.example.com/none", "price": 1.0}]}) + "\n", encoding="utf-8")
    folder = tmp_path / "run.jsonl.html" / "shop.example.com"
    folder.mkdir(parents=True)
    (folder / (hashlib.sha1(url.encode()).hexdigest()[:12] + ".html")).write_text(_ld("49.99"), encoding="utf-8")
    pages = list(audit._iter_run_pages(["run.jsonl"], tmp_path))
    assert [(d, u, p) for d, u, p, _ in pages] == [("shop.example.com", url, 49.99)]      # a page that was not saved is skipped


def test_gzip_pages_saved_for_priced_results_are_read_too(tmp_path, monkeypatch):
    from importlib import util
    spec = util.spec_from_file_location("measure_store_coverage", BACKEND / "scripts" / "measure_store_coverage.py")
    measure = util.module_from_spec(spec)
    spec.loader.exec_module(measure)
    url = "https://shop.example.com/p/widget"
    monkeypatch.setattr(measure, "HTML_DIR", tmp_path / "run.jsonl.html")
    measure.save_priced_html(url, _ld("49.99"))
    (tmp_path / "run.jsonl").write_text(json.dumps({"domain": "shop.example.com", "pages": [{"url": url, "price": 49.99}]}) + chr(10), encoding="utf-8")
    pages = list(audit._iter_run_pages(["run.jsonl"], tmp_path))
    assert len(pages) == 1 and audit.audit_page(pages[0][3], pages[0][2]) == []
    monkeypatch.setattr(measure, "HTML_DIR", None)
    measure.save_priced_html(url, "<html></html>")      # no folder configured: nothing is written, nothing fails


def test_a_listing_page_with_many_priced_products_is_not_a_missed_price():
    items = ",".join('{"@type":"Product","name":"P%d","offers":{"price":"%d.00"}}' % (i, 10 + i) for i in range(5))
    html = '<html><head><script type="application/ld+json">[%s]</script></head><body><h1>Shirts</h1></body></html>' % items
    assert audit.audit_page(html, None) == []
