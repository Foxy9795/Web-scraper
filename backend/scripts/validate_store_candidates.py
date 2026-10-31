"""Merges the researched store candidates (docs/store_research/*.jsonl), removes duplicates and every store already in the registry, and keeps only domains that
RESOLVE IN DNS. A DNS lookup asks a resolver, not the store: no request ever reaches a store's server. Written to docs/store_research/candidates_validated.jsonl.

    python scripts/validate_store_candidates.py
"""
import concurrent.futures as cf
import json
import re
import socket
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "docs" / "store_research"
OUT = RESEARCH / "candidates_validated.jsonl"
BAD_TLD_HINTS = (".xyz", ".beer", ".ltd", ".club", ".top", ".click", ".online-shop")       # spam-looking research hits are not taken
DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


def clean(domain: str) -> str:
    d = (domain or "").strip().lower()
    if "//" in d:
        d = urlparse(d).netloc or d
    d = d.split("/")[0].split("?")[0].removeprefix("www.")
    return d


def resolves(domain: str) -> bool:
    for name in (domain, "www." + domain):
        try:
            socket.getaddrinfo(name, 443, proto=socket.IPPROTO_TCP)
            return True
        except OSError:
            continue
    return False


def main() -> None:
    existing = {line.strip().lower() for line in (RESEARCH / "existing_850_domains.txt").read_text(encoding="utf-8").splitlines() if line.strip()}
    seen = set(existing)
    rows = []
    for f in sorted(RESEARCH.glob("*.jsonl")):
        if f.name == OUT.name:
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            d = clean(r.get("domain", ""))
            if not DOMAIN_RE.match(d) or d in seen or d.endswith(BAD_TLD_HINTS):
                continue
            seen.add(d)
            r["domain"] = d
            r["file"] = f.name
            rows.append(r)
    print(f"{len(rows)} new candidates after removing the registry and duplicates")
    with cf.ThreadPoolExecutor(max_workers=48) as pool:
        alive = list(pool.map(lambda r: resolves(r["domain"]), rows))
    kept = [r for r, ok in zip(rows, alive) if ok]
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + "\n", encoding="utf-8")
    print(f"{len(kept)} resolve in DNS; dropped {len(rows) - len(kept)}")
    print("by file:", dict(Counter(r["file"] for r in kept)))
    print("by country:", dict(Counter((r.get("country") or "?") for r in kept).most_common(25)))


if __name__ == "__main__":
    main()
