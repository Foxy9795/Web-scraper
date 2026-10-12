"""Brimp: in-process Requests-style browser client with a native JavaScript runtime (no CDP server)."""
from _emit import arg, emit

url = arg("--url")
try:
    import brimp
    r = brimp.get(url, timeout=60)
    emit(getattr(r, "html", None) or getattr(r, "text", ""), getattr(r, "url", url), getattr(r, "status_code", 0))
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
