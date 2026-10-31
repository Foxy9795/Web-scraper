import gzip
import json
from types import SimpleNamespace

from app.core.config import settings
from app.services import app_runtime as rt
from app.services import data_hoard


def _setup(monkeypatch, tmp_path, on):
    monkeypatch.setattr(rt, "_settings_path", lambda: tmp_path / "app_runtime.json")
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    rt.save_settings(store_all_data=on)


def test_off_by_default_writes_nothing(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, False)
    data_hoard.note_record("https://shop.test/p/1", "shop.test", SimpleNamespace(price=9.5, title="x"), "L1")
    data_hoard.note_page("https://shop.test/p/1", "shop.test", "<html>x</html>")
    assert not (tmp_path / "all_scraped").exists()


def test_on_keeps_every_record_and_page(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, True)
    data_hoard.note_record("https://shop.test/p/1", "shop.test", SimpleNamespace(price=9.5, title="x"), "L1")
    data_hoard.note_record("https://shop.test/p/1", "shop.test", {"price": 9.0}, "L2")
    data_hoard.note_page("https://shop.test/p/1", "shop.test", "<html>x</html>")
    files = list((tmp_path / "all_scraped").rglob("*"))
    rec = next(f for f in files if f.name == "records.jsonl")
    lines = [json.loads(x) for x in rec.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2 and lines[0]["data"]["price"] == 9.5 and lines[1]["layer"] == "L2"
    page = next(f for f in files if f.name.endswith(".html.gz"))
    assert "<html>x</html>" in gzip.open(page, "rt", encoding="utf-8").read()


def test_searches_and_new_arrivals_are_kept_only_when_on(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, False)
    data_hoard.note_search_page("20261031T0_ab", "shop.test", "https://shop.test/search?q=x", "<html>s</html>")
    data_hoard.note_arrivals("shop.test", [{"title": "a", "price": 1}])
    assert not (tmp_path / "all_scraped").exists()
    _setup(monkeypatch, tmp_path, True)
    data_hoard.note_search_page("20261031T0_ab", "shop.test", "https://shop.test/search?q=x", "<html>s</html>")
    data_hoard.note_arrivals("shop.test", [{"title": "a", "price": 1}, {"title": "b", "price": 2}])
    files = {f.name for f in (tmp_path / "all_scraped").rglob("*") if f.is_file()}
    assert "shop.test.html.gz" in files and "shop.test.jsonl" in files
    jl = next(f for f in (tmp_path / "all_scraped").rglob("shop.test.jsonl"))
    assert len(jl.read_text(encoding="utf-8").splitlines()) == 2
