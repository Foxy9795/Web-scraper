import json
from collections import Counter

no_price_stores = []
blocked_stores = []
no_prod_stores = []
wrong_stores = []

with open('coverage_2000.jsonl', encoding='utf-8') as f:
    for line in f:
        row = json.loads(line)
        outcome = row.get('outcome')
        if outcome == 'NO_PRICE':
            no_price_stores.append(row)
        elif outcome == 'BLOCKED':
            blocked_stores.append(row)
        elif outcome == 'NO_PRODUCT_FOUND':
            no_prod_stores.append(row)
        elif outcome == 'WRONG':
            wrong_stores.append(row)

print(f"Total NO_PRICE: {len(no_price_stores)}, BLOCKED: {len(blocked_stores)}, NO_PRODUCT_FOUND: {len(no_prod_stores)}, WRONG: {len(wrong_stores)}")

failures = Counter()
for s in no_price_stores:
    for p in s.get('pages', []):
        failures[p.get('failure') or p.get('layer', 'unknown')] += 1

print("\n--- Failure reasons for NO_PRICE pages ---")
for k, v in failures.most_common(15):
    print(f"  {k}: {v}")

print("\n--- First 15 NO_PRICE stores with details ---")
for s in no_price_stores[:15]:
    name = s.get('name')
    domain = s.get('domain')
    disc = s.get('discovery')
    pages = s.get('pages', [])
    first_p = pages[0] if pages else {}
    print(f"  {name} ({domain}) [disc={disc}]: layer={first_p.get('layer')} fail={first_p.get('failure')} url={first_p.get('url')[:80] if first_p.get('url') else ''}")

print("\n--- BLOCKED breakdown by discovery ---")
blocked_disc = Counter(s.get('discovery') for s in blocked_stores)
for k, v in blocked_disc.most_common():
    print(f"  {k}: {v}")

if wrong_stores:
    print("\n--- WRONG stores ---")
    for s in wrong_stores:
        print(f"  {s.get('name')} ({s.get('domain')}): {s.get('pages')}")
