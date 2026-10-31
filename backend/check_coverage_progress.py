import json
from collections import Counter

total = 0
outcomes = Counter()
domains = set()
last_records = []

path = r"c:\Users\siddh\Desktop\Sid Project\Python\Claude\pricehound test\Web-scraper\backend\coverage_2000.jsonl"
with open(path, "r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            total += 1
            outcomes[data.get("outcome", "UNKNOWN")] += 1
            if "domain" in data:
                domains.add(data["domain"])
            last_records.append(data)
            if len(last_records) > 5:
                last_records.pop(0)
        except Exception:
            pass

pct = (total / 2000.0) * 100
print(f"Total stores done: {total} / 2000 ({pct:.2f}%)")
print(f"Unique domains: {len(domains)}")
print("Outcome breakdown:")
for k, v in outcomes.most_common():
    print(f"  {k}: {v} ({v / total * 100:.1f}%)")

print("\nLast 5 completed stores in progress:")
for r in last_records:
    store = r.get("store_name") or r.get("name") or "Unknown"
    dom = r.get("domain", "")
    idx = r.get("index", "")
    out = r.get("outcome", "")
    price = f"{r.get('price')} {r.get('currency')}" if r.get('price') else "No price"
    print(f"  Index {idx}: {store} ({dom}) -> {out} [{price}]")
