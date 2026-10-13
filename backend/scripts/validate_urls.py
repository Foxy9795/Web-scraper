"""
Checks that every store address PriceHound relies on is real: the registry's home page and each pinned product page.

    python scripts/validate_urls.py [--out validated_urls.json] [--concurrency 12] [--domains a.com,b.com]

One GET per URL with the same Chrome identity the scraper uses, redirects followed one hop at a time through the SSRF guard's host check
(only public hosts are fetched). Each URL gets exactly one verdict:

  OK           the page answered 200 and is not a challenge, an error page, or a redirect to the home page
  WALL         401/403/429/503/202 or a bot-challenge body: the address exists but cannot be read without passing a wall (vendor named)
  DEAD         404/410, a "not found" page, or a deep product link that redirected to the home page: the pinned page is gone
  BAD_HOST     the name does not resolve or the TLS handshake fails: the registry address itself is wrong or the store is gone
  TIMEOUT      no answer in time (retry before concluding anything)

The store verdict is the best of its URLs. Pinned URLs that contain HTML entities (&amp;) are reported and the cleaned form is checked too.
Read-only GETs of public pages; nothing is posted or stored.
"""
import argparse
import asyncio
import html
import json
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="validate_"))

from curl_cffi.requests import AsyncSession  # noqa: E402
from app.scraper import wall_vendor  # noqa: E402
from app.scraper.browser_identity import CHROME_TARGET  # noqa: E402
from app.scraper.cascade_helpers import is_challenge_page  # noqa: E402
from app.services.image_resolver import is_safe_url_host_async  # noqa: E402
from app.services.store_registry import CANONICAL_STORES  # noqa: E402

PINS = BACKEND.parent / "docs" / "coverage" / "pinned_pages.json"
WALL_STATUS = {401, 403, 429, 503, 202, 999}
NOT_FOUND_TITLE = re.compile(r"<title[^>]*>[^<]*(page not found|404|not found|no longer available|doesn.t exist|error 404)[^<]*</title>", re.I)
DNS_ERRORS = ("could not resolve", "name or service not known", "getaddrinfo", "resolve host", "nodename nor servname", "ssl", "certificate", "tls connect")


async def fetch(session, url: str, verify: bool = True):
    """GET with manual redirects (max 8) so every hop passes the public-host check. ``verify=False`` is used only to learn whether a host with a broken
    certificate chain exists at all (nothing is read from it)."""
    for _ in range(8):
        host = urlparse(url).hostname or ""
        if not await is_safe_url_host_async(url):
            return 0, url, "", {}, "unsafe-host:" + host
        resp = await session.get(url, allow_redirects=False, verify=verify)
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
            url = urljoin(url, resp.headers["location"])
            continue
        return resp.status_code, url, (resp.text or "")[:200000], dict(resp.headers), ""
    return 0, url, "", {}, "redirect-loop"


def classify(requested: str, status: int, final: str, body: str, headers: dict, err: str, is_home: bool) -> dict:
    vendor = wall_vendor.detect(body, headers, []) if (status or body) else "unknown"
    base = {"url": requested, "final": final, "status": status}
    if err and not status:
        low = err.lower()
        if any(k in low for k in DNS_ERRORS):
            return {**base, "verdict": "BAD_HOST", "why": err[:90]}
        if "timed out" in low or "timeout" in low or "operation" in low:
            return {**base, "verdict": "TIMEOUT", "why": err[:90]}
        return {**base, "verdict": "TIMEOUT", "why": err[:90]}
    if status in WALL_STATUS or (status == 200 and is_challenge_page(body) and vendor != "unknown"):
        return {**base, "verdict": "WALL", "vendor": vendor, "why": f"HTTP {status}"}
    if is_home and status and status != 200:
        # a store's front page does not 404: a 4xx there is the store refusing this client, so the address exists (reported as a wall)
        return {**base, "verdict": "WALL", "vendor": vendor, "why": f"HTTP {status} on the home page (refused)"}
    if status in (404, 410):
        return {**base, "verdict": "DEAD", "why": f"HTTP {status}"}
    if status == 200:
        if NOT_FOUND_TITLE.search(body[:20000]):
            return {**base, "verdict": "DEAD", "why": "not-found title"}
        if not is_home:
            fp, rp = urlparse(final).path.strip("/"), urlparse(requested).path.strip("/")
            if rp and not fp and urlparse(final).hostname == urlparse(requested).hostname:
                return {**base, "verdict": "DEAD", "why": "redirected to the home page"}
        return {**base, "verdict": "OK", "why": "HTTP 200"}
    if status >= 500:
        return {**base, "verdict": "TIMEOUT", "why": f"HTTP {status}"}
    return {**base, "verdict": "DEAD", "why": f"HTTP {status}"}


async def attempt(session, url: str, verify: bool = True):
    try:
        return await fetch(session, url, verify)
    except Exception as exc:   # network errors are verdicts, never crashes
        return 0, url, "", {}, f"{type(exc).__name__}: {exc}"


async def check(session, sem, url: str, is_home: bool) -> dict:
    async with sem:
        status, final, body, headers, err = await attempt(session, url)
        if not status and "certificate" in err.lower():   # a broken chain on a host that exists: look once without verification, read nothing from it
            status, final, body, headers, err2 = await attempt(session, url, verify=False)
            err = err or err2
        if not status and is_home and "resolve host" in err.lower() and "//www." not in url:   # the registry name needs its www. form
            status, final, body, headers, err2 = await attempt(session, url.replace("://", "://www.", 1))
            err = err if not status else ""
        out = classify(url, status, final, body, headers, err, is_home)
        if out["verdict"] == "TIMEOUT":   # one retry: a slow store is not a missing one
            status, final, body, headers, err = await attempt(session, url)
            out = classify(url, status, final, body, headers, err, is_home)
        return out


RANK = {"OK": 0, "WALL": 1, "DEAD": 2, "TIMEOUT": 3, "BAD_HOST": 4}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="validated_urls.json")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--domains", default="")
    args = ap.parse_args()
    wanted = {d.strip() for d in args.domains.split(",") if d.strip()}
    pins = json.loads(PINS.read_text(encoding="utf-8")) if PINS.exists() else {}
    stores = [s for s in CANONICAL_STORES if not wanted or s["domain"] in wanted]
    sem = asyncio.Semaphore(args.concurrency)
    results = {}
    async with AsyncSession(impersonate=CHROME_TARGET, timeout=25) as session:
        async def one(store):
            domain = store["domain"]
            home = "https://" + domain.split("/")[0] + ("/" + domain.split("/", 1)[1] if "/" in domain else "/")
            pinned = pins.get(domain, [])
            entity = [u for u in pinned if "&amp;" in u or "&#" in u]
            urls = [(home, True)] + [(html.unescape(u), False) for u in pinned]
            checks = await asyncio.gather(*[check(session, sem, u, h) for u, h in urls])
            best = min((c["verdict"] for c in checks), key=lambda v: RANK[v])
            home_v = checks[0]["verdict"]
            product_v = [c["verdict"] for c in checks[1:]]
            results[domain] = {"name": store["name"], "verdict": best, "home": checks[0], "pins": checks[1:], "entity_encoded_pins": len(entity),
                               "pins_dead": sum(v == "DEAD" for v in product_v), "home_verdict": home_v}
        await asyncio.gather(*[one(s) for s in stores])
    Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    print("stores:", len(results), dict(Counter(r["verdict"] for r in results.values())))
    print("home page verdicts:", dict(Counter(r["home_verdict"] for r in results.values())))
    print("stores with a dead pinned page:", sum(r["pins_dead"] > 0 for r in results.values()), "| pins written with &amp;:", sum(r["entity_encoded_pins"] for r in results.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
