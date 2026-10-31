import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import handcheck_score  # noqa: E402
import handcheck_sheet  # noqa: E402


def test_score_counts_price_and_stock_and_ignores_empty_rows():
    rows = [
        {"id": "1", "store": "A", "url": "u1", "our_price": "100.00", "your_price": "100", "our_stock": "in_stock", "your_stock": "in_stock"},
        {"id": "2", "store": "B", "url": "u2", "our_price": "1,299.00", "your_price": "1299", "our_stock": "in_stock", "your_stock": "out_of_stock"},
        {"id": "3", "store": "C", "url": "u3", "our_price": "50", "your_price": "60", "our_stock": "unknown", "your_stock": "in_stock"},
        {"id": "4", "store": "D", "url": "u4", "our_price": "10", "your_price": "", "our_stock": "in_stock", "your_stock": ""},
        {"id": "5", "store": "E", "url": "u5", "our_price": "10", "your_price": "", "our_stock": "in_stock", "your_stock": "page_gone"},
    ]
    r = handcheck_score.score(rows)
    assert r["price_checked"] == 3 and r["price_right"] == 2 and r["wrong_price_examples"][0]["id"] == "3"
    assert r["stock_checked"] == 2 and r["stock_right"] == 1 and r["stock_unknown_by_pricehound"] == 1 and r["page_gone"] == 1


def test_number_parsing_of_european_and_indian_formats():
    assert handcheck_score._num("1.299,00") == 1299.0 and handcheck_score._num("1,29,999") == 129999.0 and handcheck_score._num("12,5") == 12.5 and handcheck_score._num("") is None


def test_interval_is_wider_for_fewer_checks():
    lo1, hi1 = handcheck_score.wilson(190, 200)
    lo2, hi2 = handcheck_score.wilson(19, 20)
    assert (hi2 - lo2) > (hi1 - lo1) and lo1 < 95.0 < hi1


def test_sheet_picks_one_page_per_store_and_is_reproducible(tmp_path):
    lines = [json.dumps({"domain": f"s{i}.example", "name": f"S{i}", "pages": [{"url": f"https://s{i}.example/p/{j}", "price": 10 + j, "currency": "USD"} for j in range(3)]}) for i in range(10)]
    f = tmp_path / "run.jsonl"
    f.write_text("\n".join(lines), encoding="utf-8")
    a = handcheck_sheet.pick_pages(f, 5, 1)
    b = handcheck_sheet.pick_pages(f, 5, 1)
    assert [p["url"] for _, p in a] == [p["url"] for _, p in b] and len({row["domain"] for row, _ in a}) == 5
