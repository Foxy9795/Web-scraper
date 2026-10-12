"""Scrapling DynamicFetcher: Playwright-driven real Chrome with Scrapling's fingerprint hardening (lighter than StealthyFetcher)."""
from _emit import arg, emit

url, proxy, chrome = arg("--url"), arg("--proxy"), arg("--chrome")
try:
    from scrapling.fetchers import DynamicFetcher
    kw = dict(headless=True, network_idle=True, timeout=60000)
    if chrome:
        kw["executable_path"] = chrome   # the installed Chrome (Scrapling would otherwise look in a per-user folder)
    if proxy:
        kw["proxy"] = proxy
    r = DynamicFetcher.fetch(url, **kw)
    html = getattr(r, "html_content", None) or (r.body.decode("utf-8", "replace") if getattr(r, "body", None) else "")
    emit(html, getattr(r, "url", url), getattr(r, "status", 0))
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
