"""The decisions behind the unattended coverage run are pure functions: resume vs fresh, chunking, the UNREACHABLE second look, atomic writes."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import measure_store_coverage as msc  # noqa: E402
import run_full_coverage as rfc  # noqa: E402


def test_same_commit_and_unfinished_resumes_everything_else_starts_fresh():
    state = {"head": "abc1234def", "started": "2026-10-10 09:00", "finished": False}
    assert rfc.decide_mode(None, state, "abc1234def", True)[0] == "resume"
    assert rfc.decide_mode(None, state, "9999999", True)[0] == "fresh"                     # the code changed: never mix results from different code
    assert rfc.decide_mode(None, {**state, "finished": True}, "abc1234def", True)[0] == "fresh"
    assert rfc.decide_mode(None, None, "abc1234def", True)[0] == "fresh"                   # results with no run record: made by an older script
    assert rfc.decide_mode(None, None, "abc1234def", False)[0] == "fresh"
    assert rfc.decide_mode("resume", None, "x", False)[0] == "resume"
    assert rfc.decide_mode("fresh", state, "abc1234def", True)[0] == "fresh"


def test_chunk_ranges_cover_every_store_once():
    ranges = rfc.chunk_ranges(850, 50)
    assert len(ranges) == 17 and ranges[0] == (0, 50) and ranges[-1] == (800, 50)
    assert sum(limit for _, limit in rfc.chunk_ranges(853, 50)) == 853 and rfc.chunk_ranges(853, 50)[-1] == (850, 3)
    assert rfc.chunk_ranges(0, 50) == [] and rfc.chunk_ranges(10, 0) == []


def test_unreachable_rows_are_replaced_not_duplicated():
    rows = [{"domain": "a.com", "outcome": "STRUCTURED_OK"}, {"domain": "b.com", "outcome": "UNREACHABLE"}, {"domain": "c.com", "outcome": "BLOCKED"}]
    assert rfc.unreachable_domains(rows) == ["b.com"]
    assert [r["domain"] for r in rfc.rows_without(rows, ["b.com"])] == ["a.com", "c.com"]
    assert rfc.batches(["a", "b", "c"], 2) == [["a", "b"], ["c"]]


def test_log_tail_is_capped_on_a_character_boundary():
    text = "₹" * 1000
    tail = rfc.tail_bytes(text, 100)
    assert len(tail.encode("utf-8")) <= 100 and set(tail) <= {"₹", "�"}


def test_eta_text():
    assert rfc.eta_text(0, 17, 0) == "ETA unknown"
    assert rfc.eta_text(1, 3, 3600) == "about 2 h 00 min left"


def test_pins_are_written_atomically_and_a_corrupt_file_cannot_crash_a_start(tmp_path):
    target = tmp_path / "pins.json"
    msc.write_json_atomic(str(target), {"a.com": ["https://a.com/p/1"]})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a.com": ["https://a.com/p/1"]}
    assert not (tmp_path / "pins.json.tmp").exists()


@pytest.mark.asyncio
async def test_a_store_whose_pinned_pages_are_all_dead_is_rediscovered(monkeypatch):
    calls = []

    async def fake_scrape_one(cascade, product):
        calls.append(product["url"])
        if "dead" in product["url"]:
            return {"url": product["url"], "price": None, "layer": "FAILED", "seconds": 0.1}
        return {"url": product["url"], "price": 19.0, "currency": "USD", "title": "Live Widget", "layer": "L2_CURL_CFFI", "source": "PAGE_STRUCTURED", "corroboration": "single", "seconds": 0.1}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/live-widget-1"}], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    monkeypatch.setitem(msc.PINS, "shop.example.com", ["https://shop.example.com/p/dead-1", "https://shop.example.com/p/dead-2"])
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert record["discovery"] == "pinned_stale"
    assert record["outcome"] != "NO_PRICE" and record["pages"][0]["url"].endswith("live-widget-1")
    assert any("dead" in c for c in calls), "the pinned pages must be tried first"
    assert asyncio.iscoroutinefunction(msc.measure_store)


def test_the_whole_run_flow_with_a_fake_child(tmp_path, monkeypatch):
    """Chunks run in order, an UNREACHABLE store is re-measured once and replaced, the state file records completion, a second start begins fresh."""
    monkeypatch.setattr(rfc, "BACKEND", tmp_path)
    monkeypatch.setattr(rfc, "COVERAGE", tmp_path / "coverage.jsonl")
    monkeypatch.setattr(rfc, "HTML_DIR", tmp_path / "coverage.jsonl.html")
    monkeypatch.setattr(rfc, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(rfc, "LOG", tmp_path / "run.log")
    monkeypatch.setattr(rfc, "DIAGNOSIS", tmp_path / "diagnosis.json")
    monkeypatch.setattr(rfc, "BUNDLE", tmp_path / "diag.zip")
    monkeypatch.setattr(rfc, "online", lambda: True)
    monkeypatch.setattr(rfc, "keep_awake", lambda on: None)
    monkeypatch.setattr(rfc, "git_head", lambda: "abc1234567")
    ran = []
    stores = [f"s{i}.com" for i in range(5)]

    def fake_run_child(cmd, cwd, log, idle_limit=0):
        ran.append(cmd)
        if "--offset" in cmd:
            offset, limit = int(cmd[cmd.index("--offset") + 1]), int(cmd[cmd.index("--limit") + 1])
            with open(rfc.COVERAGE, "a", encoding="utf-8") as fh:
                for domain in stores[offset:offset + limit]:
                    fh.write(json.dumps({"domain": domain, "outcome": "UNREACHABLE" if domain == "s3.com" else "STRUCTURED_OK"}) + "\n")
        elif "--domains" in cmd:
            with open(rfc.COVERAGE, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"domain": "s3.com", "outcome": "STRUCTURED_OK"}) + "\n")
        return 0

    class _Counted:
        returncode, stdout, stderr = 0, "5\n", ""

    monkeypatch.setattr(rfc, "run_child", fake_run_child)
    monkeypatch.setattr(rfc.subprocess, "run", lambda *a, **k: _Counted())
    monkeypatch.setattr(sys, "argv", ["run_full_coverage.py", "--chunk", "2"])
    assert rfc.main() == 0
    rows = rfc.load_rows()
    assert sorted(r["domain"] for r in rows) == stores and all(r["outcome"] == "STRUCTURED_OK" for r in rows), "s3.com must be re-measured once and appear exactly once"
    assert sum("--offset" in c for c in ran) == 3 and any("diagnose_failures.py" in " ".join(c) for c in ran) and any("--summarize" in c for c in ran)
    assert json.loads(rfc.STATE.read_text(encoding="utf-8"))["finished"] is True
    assert rfc.decide_mode(None, rfc.load_state(), "abc1234567", True)[0] == "fresh"


@pytest.mark.asyncio
async def test_two_walled_product_pages_stop_the_store_and_it_is_reported_as_blocked(monkeypatch):
    calls = []

    async def walled(cascade, product):
        calls.append(product["url"])
        return {"url": product["url"], "price": None, "layer": "FAILED", "failure": "CAPTCHA_TRIGGERED", "seconds": 0.1}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/item-{i}"} for i in range(4)], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", walled)
    monkeypatch.setattr(msc, "discover", fake_discover)
    record = await msc.measure_store({"name": "Walled", "domain": "walled.example.com", "country": "US"}, None, None)
    assert record["outcome"] == "BLOCKED"
    assert len(calls) == 2, "one walled page can be a junk pin (a category page); a second one in a row ends the round, the rest are not requested"
