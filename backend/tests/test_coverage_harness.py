"""The coverage harness must judge failed pages by the HTML the cascade itself saw (not a weaker re-fetch) and use the shared Chrome identity."""
import asyncio
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diagnose_failures as diag  # noqa: E402
import measure_store_coverage as msc  # noqa: E402


class _FakeCascade:
    def __init__(self, html):
        self._html = html

    async def scrape(self, url):
        from app.scraper.cascade import note_seen_page
        await asyncio.sleep(0)
        note_seen_page(self._html, rendered=True)     # what the cascade's own layers saw
        return None, "FAILED"


@pytest.mark.asyncio
async def test_a_failed_pages_html_is_saved_and_found_by_the_diagnosis(tmp_path, monkeypatch):
    monkeypatch.setattr(msc, "HTML_DIR", tmp_path / "coverage.jsonl.html")
    url = "https://www.example-store.com/p/linen-shirt-123456"
    result = await msc.scrape_one(_FakeCascade("<html><body>rendered by the browser layer</body></html>"), {"url": url})
    assert result["price"] is None
    assert diag.saved_html(tmp_path / "coverage.jsonl.html", "example-store.com", url) == "<html><body>rendered by the browser layer</body></html>"


@pytest.mark.asyncio
async def test_nothing_is_saved_when_the_cascade_saw_no_page(tmp_path, monkeypatch):
    monkeypatch.setattr(msc, "HTML_DIR", tmp_path / "html")
    await msc.scrape_one(_FakeCascade(""), {"url": "https://www.example-store.com/p/x-1"})
    assert not (tmp_path / "html").exists()


def test_discovery_uses_the_shared_chrome_identity():
    assert "chrome124" not in (SCRIPTS / "measure_store_coverage.py").read_text(encoding="utf-8")
    assert msc.CHROME_TARGET
