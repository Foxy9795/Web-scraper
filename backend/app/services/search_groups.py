"""Group search results that are the SAME product sold by different stores.

Thin wrapper over ``product_groups.build_groups`` (the rules the store archive already uses: barcode, part number, brand + model code
confirmed by ``entity_matcher.is_exact_entity_match``, then near-identical titles; a different colour/size/storage/condition is never merged;
one store never joins a group twice). Search results carry only a title, an address and a store, so only the title rules apply.
Nothing here contacts a store.
"""
from __future__ import annotations

from typing import Any, Dict, List

MAX_ITEMS = 5000


def group_search_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """items: dicts with item_id, title, url, store_domain. Returns groups of 2+ stores:
    {"group_id", "item_ids": [...], "stores": n, "basis": how the strongest link was made, "confidence"}.
    Items in no group are simply absent (the caller shows them alone)."""
    from app.services.product_groups import build_groups

    recs: List[Dict[str, Any]] = []
    for it in items[:MAX_ITEMS]:
        iid = it.get("item_id")
        title = (it.get("title") or "").strip()
        if not iid or not title:
            continue
        recs.append({
            "domain": str(it.get("store_domain") or ""),
            "product_key": str(iid),
            "title": title,
            "own_title": title,
            "title_source": "store_page",
            "url": it.get("url"),
            "gtin": None,
            "mpn": None,
            "brand": None,
            "tracked_id": None,
            "tracked_title": None,
        })
    if len(recs) < 2:
        return []
    built = build_groups(recs)
    best = built["best_edge"]
    out: List[Dict[str, Any]] = []
    for g in built["groups"]:
        idxs = g["idxs"]
        if len({recs[k]["domain"] for k in idxs}) < 2:
            continue
        links = [best[k] for k in idxs if k in best]
        basis, conf = max(links, key=lambda b: b[1]) if links else ("title_similarity", 0.0)
        ids = sorted(recs[k]["product_key"] for k in idxs)
        out.append({
            "group_id": f"g-{ids[0][:12]}",
            "item_ids": ids,
            "stores": len({recs[k]["domain"] for k in idxs}),
            "basis": basis,
            "confidence": conf,
        })
    out.sort(key=lambda g: (-g["stores"], g["group_id"]))
    return out
