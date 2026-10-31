"""Behaviour of the third-party tools PriceHound adopted: json-repair, frostwork, py-moneyed, courlan (via archive discovery), pytest-regressions."""
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from app.scraper import archive_discovery
from app.scraper.embedded_state_extractor import _lenient_loads
from app.scraper.jsonld_extractor import _jsonld_script_texts, _loads_jsonld, extract_schema_jsonld
from app.services.currency import format_currency_amount, minor_unit_digits

FIXTURES = Path(__file__).parent / "fixtures" / "html"
PAGES = sorted(p for p in FIXTURES.glob("*.html"))


def test_json_repair_completes_a_cut_off_json_ld_block():
    truncated = '{"@context":"https://schema.org","@type":"Product","name":"Acme Trail Shoe","offers":{"@type":"Offer","price":"89.50","priceCurrency":"USD"'
    html = f'<html><head><script type="application/ld+json">{truncated}</script></head><body></body></html>'
    got = extract_schema_jsonld(html, "https://shop.example/p/acme-trail-shoe")
    assert got is not None and got.price == 89.5 and got.currency == "USD"


def test_json_repair_never_invents_a_price_from_garbage():
    assert _loads_jsonld("this is not json at all") is None
    html = '<script type="application/ld+json">{"@type":"Product","name":"Acme"</script>'
    got = extract_schema_jsonld(html, "https://shop.example/p/acme")
    assert got is None or not got.price


def test_embedded_state_falls_back_to_repair_for_a_truncated_literal():
    assert _lenient_loads('{"product": {"title": "Acme", "price": 89.5, "variants": [1, 2')["product"]["price"] == 89.5
    with pytest.raises(ValueError):
        _lenient_loads("")


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_frostwork_finds_the_same_json_ld_blocks_as_beautifulsoup(page):
    html = page.read_text(encoding="utf-8", errors="replace")
    expected = len(BeautifulSoup(html, "lxml").find_all("script", type=lambda t: t and "ld+json" in t.lower()))
    assert len(_jsonld_script_texts(html)) == expected


def test_minor_unit_digits_follow_iso_4217():
    assert minor_unit_digits("USD") == 2 and minor_unit_digits("EUR") == 2
    assert minor_unit_digits("JPY") == 0 and minor_unit_digits("KRW") == 0 and minor_unit_digits("IDR") == 0   # IDR: ISO says 2, stores show none
    assert minor_unit_digits("CLP") == 0 and minor_unit_digits("ISK") == 0
    assert minor_unit_digits("KWD") == 3 and minor_unit_digits("BHD") == 3
    assert minor_unit_digits("NOT-A-CODE") == 2
    assert format_currency_amount(1.5, "KWD") in ("KWD 1.500", "KD 1.500") and format_currency_amount(1234.5, "CLP").endswith("1,234")


ARCHIVE_URLS = """\
https://www.shop.example/p/blue-kettle-123456?utm_source=newsletter#reviews
https://shop.example/p/blue-kettle-123456
https://www.shop.example/p/red-kettle-654321
https://www.shop.example/static/app.js
https://www.shop.example/images/kettle.jpg
https://cdn.other-site.example/p/not-ours
javascript:void(0)
https://www.shop.example/login
"""


def test_archive_urls_are_cleaned_to_same_site_pages_only():
    cleaned = archive_discovery._clean(ARCHIVE_URLS.splitlines(), "shop.example")
    assert "https://www.shop.example/p/red-kettle-654321" in cleaned
    assert not any("utm_source" in u or u.endswith(".js") or u.endswith(".jpg") or "other-site" in u or "javascript" in u for u in cleaned)
    assert len([u for u in cleaned if "blue-kettle-123456" in u]) == 1   # the tracked and plain forms are one address


@pytest.mark.asyncio
async def test_archive_lookup_runs_waymore_without_a_shell_and_validates_the_domain(monkeypatch, tmp_path):
    seen = {}

    def fake_run(args, timeout, env=None, cwd=None, cancel=None):
        seen["args"] = args
        out = args[args.index("-oU") + 1]
        Path(out).write_text(ARCHIVE_URLS, encoding="utf-8")
        return b""

    monkeypatch.setattr(archive_discovery, "waymore_path", lambda: "waymore.exe")
    monkeypatch.setattr(archive_discovery.binary_tools, "run_blocking", fake_run)
    urls = await archive_discovery.archive_urls("shop.example")
    assert seen["args"][:4] == ["waymore.exe", "-i", "shop.example", "-mode"] and "https://www.shop.example/p/red-kettle-654321" in urls
    seen.clear()
    assert await archive_discovery.archive_urls("shop.example; rm -rf /") == [] and not seen   # a bad name never reaches the argument list


@pytest.mark.parametrize("page", [p for p in PAGES if p.stem in {"bestbuy", "target", "newegg", "nike", "sephora", "costco"}], ids=lambda p: p.stem)
def test_json_ld_extraction_is_stable_across_the_recorded_pages(page, data_regression):
    """pytest-regressions baseline (tests/test_adopted_tools/*.yml): any change in what the JSON-LD extractor reads from a recorded page shows up as a diff."""
    html = page.read_text(encoding="utf-8", errors="replace")
    got = extract_schema_jsonld(html, f"https://www.{page.stem}.example/p/x")
    data_regression.check({} if got is None else {"title": got.title, "price": got.price, "currency": got.currency, "sku": got.sku})


def test_documented_tool_paths_are_read_from_the_pricehound_names(monkeypatch):
    from app.core.config import Settings
    monkeypatch.setenv("PRICEHOUND_TOOLS_PYTHON", "C:/tools/python.exe")
    monkeypatch.setenv("PRICEHOUND_TOOLS_BIN", "C:/tools/bin")
    cfg = Settings()
    assert cfg.TOOLS_PYTHON == "C:/tools/python.exe" and cfg.TOOLS_BIN_DIR == "C:/tools/bin"
