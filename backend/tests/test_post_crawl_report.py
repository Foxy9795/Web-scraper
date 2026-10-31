import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import post_crawl_report as pcr  # noqa: E402


def test_tally_reports_clean_and_priced_separately():
    rows = [{"outcome": o} for o in ["STRUCTURED_OK"] * 6 + ["DOM_ONLY"] * 2 + ["NO_PRICE", "BLOCKED"]]
    t = pcr.tally(rows)
    assert t["stores"] == 10 and t["clean"] == 6 and t["clean_pct"] == 60.0 and t["priced"] == 8 and t["priced_pct"] == 80.0


def test_stores_that_only_hit_network_errors_are_found_offline(tmp_path):
    import hashlib
    folder = tmp_path / "run.jsonl.html"
    err = "<html><head><title>shop.example</title></head><body><div class='error'>This site can’t be reached</div>shop.example took too long to respond. ERR_TIMED_OUT chrome-error://chromewebdata/</body></html>"
    real = "<html><body>" + "<p>a real product page with enough text to not be an error</p>" * 40 + "</body></html>"
    rows = []
    for domain, html in (("neterr.example", err), ("real.example", real)):
        url = f"https://{domain}/p/1"
        (folder / domain).mkdir(parents=True)
        (folder / domain / (hashlib.sha1(url.encode()).hexdigest()[:12] + ".html")).write_text(html, encoding="utf-8")
        rows.append({"domain": domain, "outcome": "NO_PRICE", "pages": [{"url": url}]})
    assert pcr.network_error_stores(rows, folder) == ["neterr.example"]
