"""Writes docs/STORE_LIST_2000.csv from the live registry (CANONICAL_STORES): the list to hand to whoever builds scrapers.

    python scripts/export_store_list.py
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.models.enums import CountryCode  # noqa: E402
from app.services.store_registry import CANONICAL_STORES, STORE_VERTICAL_MAP  # noqa: E402

extra = {}
try:
    extra = {r["domain"]: r for r in json.loads((ROOT / "backend" / "app" / "services" / "extra_stores.json").read_text(encoding="utf-8"))}
except OSError:
    pass

out = ROOT / "docs" / "STORE_LIST_2000.csv"
rows = []
for s in CANONICAL_STORES:
    c = s["country"]
    group = "IN" if c == CountryCode.IN else "US" if c == CountryCode.US else "WORLD"
    e = extra.get(s["domain"], {})
    rows.append([s["name"], s["domain"], group, s.get("market") or e.get("country") or "", STORE_VERTICAL_MAP[s["domain"]].value, e.get("kind") or "", e.get("confidence") or "original",
                 "added" if e else "first-850"])
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["name", "domain", "group", "market", "vertical", "kind", "confidence", "origin"])
    w.writerows(rows)
print(f"{len(rows)} stores -> {out}")
print(dict(Counter(r[2] for r in rows)))
