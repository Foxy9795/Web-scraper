"""CSV exports: formula injection from scraped text, honest blanks for unknown prices, and the deals export behind a login."""
import csv
import io

import pytest

from app.core.config import settings
from app.services.exporter import generate_deals_csv, generate_history_csv, generate_products_csv, safe_cell


@pytest.mark.parametrize("hostile", ['=HYPERLINK("http://evil.example","click")', "+1+1", "-2+3", "@SUM(A1:A9)", "\t=1+1", "\r=1+1", "  =1+1"])
def test_formula_starting_text_is_neutralised(hostile):
    cell = safe_cell(hostile)
    assert cell.startswith("'") and cell[1:] == hostile


@pytest.mark.parametrize("fine", ["Acme Trail Shoe", "https://example.com/p?a=1", "", "100% cotton", "5 - 10 years"])
def test_normal_text_is_untouched(fine):
    assert safe_cell(fine) == fine


def test_numbers_stay_numbers():
    assert safe_cell(-5) == -5 and safe_cell(12.5) == 12.5 and safe_cell(None) is None


def _rows(text):
    return list(csv.reader(io.StringIO(text)))


def test_products_csv_neutralises_scraped_fields_and_leaves_unknown_prices_blank():
    rows = _rows(generate_products_csv([
        {"id": 1, "title": '=HYPERLINK("http://evil.example")', "store_name": "@Shop", "price": None, "url": "+cmd", "winning_selector": "-x"},
        {"id": 2, "title": "Fine", "store_name": "Shop", "price": 19.99, "mrp": 29.99, "discount_pct": 33.3},
    ]))
    first, second = rows[1], rows[2]
    assert first[1].startswith("'=") and first[2].startswith("'@") and first[8].startswith("'+") and first[12].startswith("'-")
    assert first[3] == "", "an unknown price must be blank, not 0"
    assert second[3] == "19.99" and second[5] == "-33.3%"   # our own generated discount text is not mangled


def test_history_csv_neutralises_the_title():
    rows = _rows(generate_history_csv("=cmd|' /C calc'!A0", [{"timestamp": "2026-10-01T00:00:00", "price": 9.5}]))
    assert rows[1][5].startswith("'=")


def test_deals_csv_shape_and_neutralising():
    rows = _rows(generate_deals_csv([{"product_id": 7, "product_title": "=EVIL()", "store_name": "Shop", "converted_price": 10.0,
                                      "converted_original_price": None, "display_currency": "USD", "discount_percent": 12.5,
                                      "is_lowest_in_90_days": True, "url": "https://x.example/p"}]))
    assert rows[0][0] == "Product ID" and len(rows[1]) == len(rows[0])
    assert rows[1][1].startswith("'=") and rows[1][5] == "" and rows[1][8] == "True"


@pytest.fixture
def guest_off(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_GUEST_ACCESS", False)


@pytest.mark.asyncio
async def test_deals_export_needs_a_login(client, guest_off):
    assert (await client.get("/api/v1/export/deals/csv")).status_code == 401


@pytest.mark.asyncio
async def test_deals_export_returns_a_csv_download(client, guest_off, auth_headers):
    response = await client.get("/api/v1/export/deals/csv", headers=auth_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert _rows(response.text)[0][0] == "Product ID"
