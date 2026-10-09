"""
Builds docs/TARGET_STORES.json: the 500 stores this project measures and works on (200 Indian, 100 US, 200 worldwide).

    python scripts/build_target_stores.py

Selection rules (reproducible, no invented entries):
  IN     every registry store with country IN (175) plus EXTRA_IN (verified Indian retailers missing from the registry)
  US     the first 100 registry stores with country US and tier A, in registry order
  WORLD  registry stores with country GLOBAL, tier A first then tier B, in registry order, first 200
"Rank" is the registry's own priority order, NOT a traffic ranking. Every EXTRA_IN domain was fetched and confirmed to be the named retailer's
real storefront before being added; nothing here is a claim that a store works (that is what scripts/measure_store_coverage.py measures).
"""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="targets_"))

from app.services.store_registry import CANONICAL_STORES  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "TARGET_STORES.json"

# Verified (homepage fetched, title matches the retailer) and absent from CANONICAL_STORES on 2026-10-02.
EXTRA_IN = [
    ("Nykaa Fashion", "nykaafashion.com"), ("BlueStone", "bluestone.com"), ("CaratLane", "caratlane.com"), ("Tanishq", "tanishq.co.in"),
    ("Forever 21 India", "forever21.in"), ("Libas", "libas.in"), ("Blue Tokai Coffee", "bluetokaicoffee.com"), ("Sleepy Owl", "sleepyowl.co"),
    ("Tata Neu", "tataneu.com"), ("HRX", "hrxbrand.com"), ("American Tourister India", "americantourister.in"), ("VIP Industries", "vip.in"),
    ("Samsonite India", "samsonite.in"), ("Safari Bags", "safaribags.com"), ("Kent RO", "kent.co.in"), ("Havells India", "havells.com"),
    ("Bajaj Electricals", "bajajelectricals.com"), ("Preethi", "preethi.in"), ("Borosil", "borosil.com"), ("Milton", "milton.in"),
    ("Ugaoo", "ugaoo.com"), ("FNP (Ferns N Petals)", "fnp.com"), ("IGP", "igp.com"), ("Chumbak", "chumbak.com"), ("Happily Unmarried", "happilyunmarried.com"),
]


def _val(x):
    return str(getattr(x, "value", x))


def main() -> int:
    stores = []

    def add(group, name, domain, country, tier, source):
        stores.append({"name": name, "domain": domain, "country": country, "group": group, "tier": tier, "source": source})

    registry_domains = {s["domain"].lower().removeprefix("www.") for s in CANONICAL_STORES}
    for s in CANONICAL_STORES:
        if _val(s["country"]) == "IN":
            add("IN", s["name"], s["domain"], "IN", _val(s["tier"]), "registry")
    for name, domain in EXTRA_IN:
        if domain in registry_domains:
            continue
        add("IN", name, domain, "IN", "extra", "verified_extra")

    us = [s for s in CANONICAL_STORES if _val(s["country"]) == "US" and _val(s["tier"]) == "tier_a"][:100]
    for s in us:
        add("US", s["name"], s["domain"], "US", _val(s["tier"]), "registry")

    world_pool = [s for s in CANONICAL_STORES if _val(s["country"]) == "GLOBAL"]
    world_pool.sort(key=lambda s: {"tier_a": 0, "tier_b": 1}.get(_val(s["tier"]), 2))  # stable: registry order inside a tier
    for s in world_pool[:200]:
        add("WORLD", s["name"], s["domain"], "GLOBAL", _val(s["tier"]), "registry")

    seen, unique = set(), []
    for s in stores:
        key = s["domain"].lower().removeprefix("www.")
        if key in seen:
            continue
        seen.add(key)
        unique.append(s)
    counts = {g: sum(1 for s in unique if s["group"] == g) for g in ("IN", "US", "WORLD")}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated": date.today().isoformat(), "counts": counts, "rules": __doc__.strip().split("Selection rules")[1].split("Every")[0].strip(), "stores": unique}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} {counts} total={len(unique)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
