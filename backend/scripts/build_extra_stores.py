"""Chooses the stores that grow the registry from 850 to 2000 and writes backend/app/services/extra_stores.json.

Targets (owner, 2026-10-29): 750 India stores, 500 US stores, 750 stores from everywhere else (no overlap with those two). The first 850 already hold 161 IN, 367 US and
322 other; this adds what is missing from docs/store_research/candidates_validated.jsonl (run scripts/validate_store_candidates.py first). Higher confidence first.
A shortfall is reported, never filled with invented stores.

    python scripts/build_extra_stores.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.models.enums import CountryCode  # noqa: E402
from app.services import store_registry as sr  # noqa: E402

TARGET = {"IN": 750, "US": 500, "WORLD": 750}
CANDIDATES = ROOT / "docs" / "store_research" / "candidates_validated.jsonl"
OUT = ROOT / "backend" / "app" / "services" / "extra_stores.json"
CONF = {"high": 0, "medium": 1, "low": 2}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def main() -> None:
    # the registry WITHOUT the previous extra file: the first 850 only
    if OUT.exists():
        OUT.unlink()
    import importlib
    importlib.reload(sr)
    have = Counter()
    for s in sr.CANONICAL_STORES:
        have["IN" if s["country"] == CountryCode.IN else "US" if s["country"] == CountryCode.US else "WORLD"] += 1
    print("first registry:", dict(have), "total", sum(have.values()))

    rows = [json.loads(line) for line in CANDIDATES.read_text(encoding="utf-8").splitlines() if line.strip()]
    pools = {"IN": [], "US": [], "WORLD": []}
    for r in rows:
        c = str(r.get("country", "")).upper()
        pools["IN" if c == "IN" else "US" if c == "US" else "WORLD"].append(r)
    chosen = []
    for key, pool in pools.items():
        need = max(0, TARGET[key] - have[key])
        pool.sort(key=lambda r: (CONF.get(str(r.get("confidence")).lower(), 3), r.get("file", "")))
        take = pool[:need]
        chosen += take
        print(f"{key}: have {have[key]}, need {need}, candidates {len(pool)}, taking {len(take)}" + ("  <-- SHORT by %d" % (need - len(take)) if len(take) < need else ""))
    out = []
    for r in chosen:
        name = (r.get("name") or r["domain"]).strip()
        out.append({"name": name, "domain": r["domain"], "slug": f"{slugify(name)}-{slugify(r['domain'])}", "country": str(r.get("country", "")).upper(),
                    "category": r.get("category"), "kind": r.get("kind"), "confidence": r.get("confidence")})
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"wrote {len(out)} stores to {OUT}; the registry now holds {sum(have.values()) + len(out)}")


if __name__ == "__main__":
    main()
