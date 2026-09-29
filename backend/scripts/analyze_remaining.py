"""Analyze remaining stores not yet in the database."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import sqlite3
import collections
from app.services.store_registry import CANONICAL_STORES

con = sqlite3.connect("pricehound.db")
c = con.cursor()
covered = {r[0].lower().split("/")[0].replace("www.", "").strip() for r in c.execute("SELECT s.domain FROM store_products sp JOIN stores s ON s.id = sp.store_id").fetchall()}
con.close()

remaining = [s for s in CANONICAL_STORES if s["domain"].lower().split("/")[0].replace("www.", "").strip() not in covered]
print(f"Currently covered: {len(covered)}")
print(f"Remaining: {len(remaining)}")

# Break down remaining by TLD
tlds = collections.Counter()
for s in remaining:
    d = s["domain"].lower().split("/")[0].strip()
    parts = d.split(".")
    multi = {"co.uk", "com.au", "co.jp", "co.in", "com.br", "co.kr", "com.mx"}
    tld = ".".join(parts[-2:]) if f"{parts[-2]}.{parts[-1]}" in multi else parts[-1]
    tlds[tld] += 1
print("Remaining by TLD:", tlds.most_common(15))

# Print all remaining store names
for i, s in enumerate(remaining):
    name = s["name"]
    domain = s["domain"]
    print(f"  [{i+1:3d}] {name:35s} -> {domain}")
