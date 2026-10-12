"""Scrapling Fetcher: HTTP with TLS impersonation and browser-like headers (no browser)."""
from _emit import arg, emit

url, proxy = arg("--url"), arg("--proxy")
try:
    from scrapling.fetchers import Fetcher
    kw = dict(impersonate="chrome", stealthy_headers=True, timeout=30, follow_redirects=True)
    if proxy:
        kw["proxy"] = proxy
    r = Fetcher.get(url, **kw)
    html = getattr(r, "html_content", None) or (r.body.decode("utf-8", "replace") if getattr(r, "body", None) else "")
    emit(html, getattr(r, "url", url), getattr(r, "status", 0))
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
