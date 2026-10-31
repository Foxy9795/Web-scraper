"""Cross-store product groups: the SAME product as seen by every store, side by side, forever.

Tree (under DATA_DIR/product_groups):
    README.md, INDEX.json, possible_matches.json
    <group-key>/
        group.json    members (one per store product: basis, confidence, variant, latest usable price, currency + display note,
                      read time, relative links), variant_conflicts (listings that state a DIFFERENT variant: never merged),
                      possible_matches (low-confidence candidates, NEVER merged), price_table, link to data/products/<id>-<slug>
                      when tracked
        prices.csv    the price comparison table, openable in a spreadsheet

Every store row takes ITS OWN page title (the title its page showed), never the tracked product's title. Colour / storage /
size / condition are read from the title and from the URL (a URL that says another colour is a conflict, not a hint).
Matching order: GTIN/EAN/UPC (1.0), tracked listing (1.0), MPN (0.95), brand + exact model-code tokens (0.9-0.95),
conservative title similarity through the existing entity matcher (<= 0.9). Different variants (colour / capacity / size / condition)
are never merged: a listing that conflicts with the group's tracked variant goes to variant_conflicts; any other different-variant
pair goes to possible_matches with the reason. Readings the archive excluded (WRONG, out of stock, not verified) never give a price.
The groups are rebuilt from store_archive; nothing in store_archive or data/products is altered (tracked product folders only
gain a small product_group.json link file).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from app.services.product_archive import atomic_write_bytes, read_json, write_json_if_changed
from app.services.store_archive import (
    MAX_PATH, SCHEMA_VERSION, USABLE_STATUSES, _parse, annotate_reading, archive_root, clean_gtin, clean_mpn, currency_display,
    domain_dirname, now_iso, title_slug,
)
from app.services.variant_pin import COLOURS as _URL_COLOURS

README_TEXT = """# PriceHound product groups

One folder per product that more than one store showed (or that is tracked): every store's version of the same product together.
Rebuild any time: `python tools/archive_coverage_runs.py --groups-only` (from backend/). Nothing in store_archive/ is changed by it.

    INDEX.json              one row per group: key, title, store_count, basis, tracked id, last_updated, possible_matches, variant_conflicts
    possible_matches.json   every pair that was NOT merged, and every listing held apart for a variant conflict (one list; its total
                            is the INDEX possible_matches count)
    <group-key>/
        group.json          members[] -- domain, product_key, title (the store's own page title), url, match_basis, confidence, variant,
                            latest usable price, currency + currency_display + currency_note, read_at, store_archive (relative path)
                            variant_conflicts[] -- listings that state a different colour / capacity than the group's tracked product, with the reason
                            possible_matches[] -- candidates kept apart, with the reason
                            price_table[] -- one row per store (currencies are not converted); excluded readings show status and reason, never a price
                            tracked_product / tracked_folder -- link to ../../products/<id>-<slug> when this is a tracked product
        prices.csv          the same price table as a spreadsheet
        superseded groups keep their folder with status "superseded" (never deleted)

match_basis: gtin | tracked_listing | mpn | brand_model_code | title_similarity.  confidence: 0-1.
A group key is gtin-<digits>, mpn-<PART>, tracked-<id>, or <brand/model slug>-<8 hex>.
"""

_COLORS = ("black", "white", "silver", "grey", "gray", "blue", "red", "green", "pink", "purple", "gold", "yellow", "orange", "brown",
           "navy", "beige", "titanium", "midnight", "starlight", "graphite", "cream", "teal", "bronze", "lavender", "violet", "ivory")
_URL_COLOURS_ALL = set(_URL_COLOURS) | {c for c in _COLORS}      # the same colour words whether they sit in a title or a URL
_GENERIC_CODES = {"hdr10", "4kuhd", "8kuhd", "oledevo", "dolby", "usbc", "usb3", "ddr4", "ddr5", "ddr3", "wifi6", "wifi7", "h264", "h265", "x86", "x64", "mp3", "mp4", "gddr6", "gddr7", "gddr6x", "lpddr5", "lpddr4"}


# ----------------------------------------------------------------------------- variant + signature
def detect_variant(title: str) -> Dict[str, Any]:
    """Variant-defining facts readable from a title: colour, storage, ram, size, condition. Empty fields are simply absent."""
    out: Dict[str, Any] = {}
    t = (title or "").lower()
    colors = sorted({("grey" if c == "gray" else c) for c in _COLORS if re.search(rf"\b{c}\b", t)})
    if colors:
        out["color"] = "/".join(colors)
    try:
        from app.scraper.entity_matcher import EntitySignature
        s = EntitySignature(title or "")
        if s.storage_gb:
            out["storage_gb"] = s.storage_gb
        if s.ram_gb:
            out["ram_gb"] = s.ram_gb
        if s.size:
            out["size"] = str(s.size)
        if s.condition and s.condition != "new":
            out["condition"] = s.condition
    except Exception:
        pass
    return out


def url_colours(url: Optional[str]) -> set:
    """Colour words in a store URL's path (e.g. 'deep-blue' in /apple-iphone-17-pro-deep-blue)."""
    if not url:
        return set()
    try:
        path = urlsplit(str(url)).path.lower()
    except ValueError:
        return set()
    out = set()
    for tok in re.findall(r"[a-z]+", path):
        if tok in _URL_COLOURS_ALL:
            out.add("grey" if tok == "gray" else tok)
    return out


def variant_facts(title: Optional[str], url: Optional[str]) -> Dict[str, Any]:
    """Title facts, plus the colour the URL names when the title names none. A URL colour that contradicts the title's is
    recorded as color_conflict (the listing is held apart, never merged)."""
    out = detect_variant(title or "")
    cols = url_colours(url)
    title_cols = set(out["color"].split("/")) if out.get("color") else set()
    if cols:
        if not title_cols:
            out["color"] = "/".join(sorted(cols))
            out["color_source"] = "url"
        elif not (title_cols & cols):
            out["color_conflict"] = f"title says {'/'.join(sorted(title_cols))}, URL says {'/'.join(sorted(cols))}"
    return out


def variant_conflict(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[str]:
    for k in sorted(set(a) & set(b)):
        if k in ("color_source", "color_conflict"):
            continue
        if a[k] != b[k]:
            return f"{k}: {a[k]} vs {b[k]}"
    if ("condition" in a) != ("condition" in b):
        return "condition: new vs " + str(a.get("condition") or b.get("condition"))
    return None


_UNIT_LIKE = re.compile(r"^\d+(?:gb|tb|mb|g|hz|khz|w|v|mah|mm|cm|m|inch|in|k|p|fps|ml|oz|lb|kg|pack|pcs|ct)$")
_STOP = {"with", "for", "the", "and", "from", "new", "set", "pack", "men", "mens", "women", "womens", "unisex", "size", "color", "colour"}
_JUNK_TITLE = re.compile(r"(access denied|just a moment|robot check|are you a human|attention required|page not found|not found|"
                         r"captcha|error 40\d|forbidden|gift\s*card|e-?gift|gift certificate|default title|untitled)", re.I)


def clean_title(title: str) -> str:
    t = re.sub(r"\s*[—–-]\s*default title\s*$", "", title or "", flags=re.I).strip()
    return t


def title_eligible(title: Optional[str]) -> bool:
    """Titles that identify nothing (error pages, gift cards, 'Default Title', 1-2 word labels) never take part in title matching."""
    t = clean_title(title or "")
    if not t or _JUNK_TITLE.search(t):
        return False
    return len(_tokset(t)) >= 3


def _tokset(title: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) >= 2 and w not in _STOP}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a or b) else 0.0


def _model_codes(title: str) -> set:
    """Distinctive model codes: letters+digits written as ONE token in the title (EP10, WH1000XM5, 5800X3D); line names stitched
    from separate words ('Air Max 90' -> max90) and capacities/units are not distinctive enough to merge on."""
    low = (title or "").lower()
    strong = set()
    for tok in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", low):
        base = tok.replace("-", "")
        if len(base) >= 4 and any(ch.isdigit() for ch in base) and any(ch.isalpha() for ch in base) and base not in _GENERIC_CODES and not _UNIT_LIKE.match(base):
            strong.add(base)
    return strong


# ----------------------------------------------------------------------------- loading
def load_tracked(products_root: Path) -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    root = Path(products_root)
    if not root.is_dir():
        return out
    for d in root.iterdir():
        if not d.is_dir() or not re.match(r"^\d+-", d.name):
            continue
        p = read_json(d / "product.json", None)
        if isinstance(p, dict) and p.get("id") is not None:
            out[int(p["id"])] = {"id": int(p["id"]), "title": p.get("title"), "brand": p.get("brand"), "gtin": clean_gtin(p.get("gtin")),
                                 "mpn": clean_mpn(p.get("mpn")), "folder": d.name}
    return out


def load_records(root: Path, tracked: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One record per store product. title = the store's own page title; tracked_title = the tracked product's name (never a store title)."""
    root = Path(root)
    recs: List[Dict[str, Any]] = []
    if not root.is_dir():
        return recs
    for sd in sorted(root.iterdir()):
        pdir = sd / "products"
        if not sd.is_dir() or not pdir.is_dir():
            continue
        store = read_json(sd / "store.json", {}) or {}
        domain = store.get("domain") or sd.name
        for p in sorted(pdir.iterdir()):
            j = read_json(p / "product.json", None)
            if not isinstance(j, dict):
                continue
            latest = j.get("latest") or {}
            excluded = j.get("latest_excluded") or None
            tid = j.get("tracked_product_id")
            trk = tracked.get(int(tid)) if tid is not None and str(tid).lstrip("-").isdigit() else None
            url = latest.get("url") or (j.get("urls") or [None])[0]
            disp, note = currency_display(latest.get("currency"), url, domain)
            own = j.get("title")                                    # the title the store's own page showed (never a tracked product's name)
            trk_title = (trk or {}).get("title")
            recs.append({
                "domain": domain, "product_key": j.get("product_key") or p.name,
                # title = what matching reads: the store's own title, else (a tracked listing only) the tracked product's name
                "title": own or trk_title, "own_title": own, "title_source": "store_page" if own else ("tracked_product" if trk_title else None),
                "tracked_title": trk_title, "url": url,
                "gtin": j.get("gtin") or (trk or {}).get("gtin"), "mpn": j.get("mpn") or (trk or {}).get("mpn"),
                "brand": (trk or {}).get("brand"), "tracked_id": int(tid) if trk else None,
                "price": latest.get("price") if latest.get("price_status") in USABLE_STATUSES else None,
                "original_price": latest.get("original_price"), "currency": latest.get("currency"),
                "currency_display": disp, "currency_note": note,
                "price_status": latest.get("price_status") if latest.get("price") is not None else None,
                "excluded_latest": ({"price_status": "excluded", "reason": excluded.get("price_excluded_reason"),
                                     "read_at": excluded.get("ts"), "class": excluded.get("class")} if excluded else None),
                "in_stock": latest.get("in_stock"), "read_at": latest.get("ts"), "first_seen": j.get("first_seen"),
                "path": f"store_archive/{sd.name}/products/{p.name}",
            })
    return recs


# ----------------------------------------------------------------------------- matching
class _UF:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> int:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)
        return min(ra, rb)


def _brand(rec: Dict[str, Any]) -> Optional[str]:
    if rec.get("brand"):
        return str(rec["brand"]).lower()
    try:
        from app.services.product_identity import infer_category_and_brand
        b = infer_category_and_brand(rec.get("title") or "")[1]
        return b.lower() if b else None
    except Exception:
        return None


def build_groups(recs: List[Dict[str, Any]], max_bucket: int = 120) -> Dict[str, Any]:
    """Pure function: records in, groups + pairs + variant conflicts out. Deterministic for the same input."""
    from app.services.matching import compute_title_similarity
    from app.scraper.entity_matcher import is_exact_entity_match

    n = len(recs)
    uf = _UF(n)
    tracked_ref: Dict[int, Dict[str, Any]] = {}
    for r in recs:
        r["_eligible"] = title_eligible(r.get("title"))
        r["_codes"] = _model_codes(r.get("title") or "") if r["_eligible"] else set()
        r["_brand"] = _brand(r)
        r["_variant"] = variant_facts(r.get("title"), r.get("url"))
        r["_conflict"] = None
        if r["_variant"].get("color_conflict"):
            who = "the page title" if r.get("title_source") == "store_page" else "the tracked product's name (the store page title is not stored)"
            r["_conflict"] = f"variant_differs ({who} and the URL disagree): {r['_variant']['color_conflict']}"
        tid = r.get("tracked_id")
        if tid is not None and not r["_conflict"]:
            if tid not in tracked_ref:
                tracked_ref[tid] = variant_facts(r.get("tracked_title"), None)
            c = variant_conflict(tracked_ref[tid], r["_variant"])
            if c:
                r["_conflict"] = f"variant_differs from the tracked product ({c})"
    edges: List[Tuple[int, int, str, float]] = []
    possible: Dict[Tuple[int, int], Dict[str, Any]] = {}
    comp_variant: Dict[int, Dict[str, Any]] = {}
    members_cache: Dict[int, List[int]] = {}
    _blocked: Dict[Tuple[int, int], str] = {}

    def comp_vars(root: int) -> Dict[str, Any]:
        return comp_variant.get(root, {})

    def _members(root: int) -> List[int]:
        if root not in members_cache:
            members_cache[root] = [k for k in range(n) if uf.find(k) == root]
        return members_cache[root]

    def try_union(i: int, j: int, basis: str, conf: float, check_variant: bool = True, fuzzy: bool = False) -> bool:
        if recs[i]["_conflict"] or recs[j]["_conflict"]:
            return False                                  # a held listing never joins a group
        ri, rj = uf.find(i), uf.find(j)
        if ri == rj:
            edges.append((i, j, basis, conf))
            return True
        if fuzzy:
            di = {recs[k]["domain"] for k in _members(ri)}
            dj = {recs[k]["domain"] for k in _members(rj)}
            if di & dj:                           # a store lists a product once: a second listing on the same store is a variant or another product
                _blocked[(i, j)] = "same_store_second_listing"
                return False
        if check_variant:
            vi = comp_vars(ri) or recs[i]["_variant"]
            vj = comp_vars(rj) or recs[j]["_variant"]
            if variant_conflict(vi, vj):
                return False
            ti = {recs[k].get("tracked_id") for k in _members(ri) if recs[k].get("tracked_id")}
            tj = {recs[k].get("tracked_id") for k in _members(rj) if recs[k].get("tracked_id")}
            if ti and tj and ti != tj:
                return False                      # two different tracked products are never merged by a fuzzy rule
        new_root = uf.union(i, j)
        merged = dict(comp_vars(ri) or recs[i]["_variant"])
        merged.update(comp_vars(rj) or recs[j]["_variant"])
        comp_variant[new_root] = merged
        members_cache.pop(ri, None)
        members_cache.pop(rj, None)
        members_cache.pop(new_root, None)
        edges.append((i, j, basis, conf))
        return True

    # A. tracked listings of one tracked product, then barcode, then part number
    by_tracked: Dict[int, List[int]] = defaultdict(list)
    by_gtin: Dict[str, List[int]] = defaultdict(list)
    by_mpn: Dict[str, List[int]] = defaultdict(list)
    for i, r in enumerate(recs):
        if r.get("tracked_id") is not None and not r["_conflict"]:
            by_tracked[r["tracked_id"]].append(i)
        g = clean_gtin(r.get("gtin"))
        if g:
            by_gtin[g].append(i)
        m = clean_mpn(r.get("mpn"))
        if m:
            by_mpn[m].append(i)
    for idxs in by_tracked.values():                  # each listing was already checked against the tracked variant
        for j in idxs[1:]:
            try_union(idxs[0], j, "tracked_listing", 1.0, check_variant=False)
    for idxs in by_gtin.values():
        for j in idxs[1:]:
            if recs[idxs[0]]["domain"] == recs[j]["domain"] and recs[idxs[0]]["product_key"] == recs[j]["product_key"]:
                continue
            if not try_union(idxs[0], j, "gtin", 1.0):
                if not (recs[idxs[0]]["_conflict"] or recs[j]["_conflict"]):
                    vc = variant_conflict(recs[idxs[0]]["_variant"], recs[j]["_variant"]) or "variant_differs"
                    possible[(min(idxs[0], j), max(idxs[0], j))] = {"similarity": 1.0, "reason": f"variant_differs (same GTIN): {vc}"}
    for idxs in by_mpn.values():
        for j in idxs[1:]:
            if recs[idxs[0]]["domain"] == recs[j]["domain"] and recs[idxs[0]]["product_key"] == recs[j]["product_key"]:
                continue
            if not try_union(idxs[0], j, "mpn", 0.95):
                if not (recs[idxs[0]]["_conflict"] or recs[j]["_conflict"]):
                    possible[(min(idxs[0], j), max(idxs[0], j))] = {"similarity": 1.0, "reason": "variant_differs (same MPN)"}

    # B. title-based: candidate pairs from shared model codes and shared rare words
    df: Counter = Counter()
    toks: List[set] = []
    for r in recs:
        t = set(w for w in re.findall(r"[a-z0-9]+", (r.get("title") or "").lower()) if len(w) >= 4 and not w.isdigit())
        toks.append(t)
        df.update(t)
    buckets: Dict[str, List[int]] = defaultdict(list)
    for i, r in enumerate(recs):
        if not r["_eligible"] or r["_conflict"]:
            continue
        for c in r["_codes"]:
            buckets["c:" + c].append(i)
        for w in sorted(toks[i], key=lambda w: (df[w], w))[:4]:
            buckets["w:" + w].append(i)
    pair_hits: Counter = Counter()
    for name, idxs in buckets.items():
        if len(idxs) < 2 or len(idxs) > max_bucket:
            continue
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if recs[i]["domain"] != recs[j]["domain"]:
                    pair_hits[(i, j)] += 2 if name.startswith("c:") else 1
    for (i, j), hits in sorted(pair_hits.items()):
        ri, rj = recs[i], recs[j]
        if not (ri["_eligible"] and rj["_eligible"]):
            continue
        if hits < 2 and not (ri["_codes"] & rj["_codes"]):
            continue
        if uf.find(i) == uf.find(j):
            continue
        ta, tb = clean_title(ri["title"]), clean_title(rj["title"])
        sim = compute_title_similarity(ta, tb)
        jac = jaccard(_tokset(ta), _tokset(tb))
        shared = ri["_codes"] & rj["_codes"]
        if sim < 0.6 and not shared:
            continue
        try:
            _s, em_ok = is_exact_entity_match(ta, tb, ri["_brand"], rj["_brand"])
        except Exception:
            em_ok = False
        vc = variant_conflict(ri["_variant"], rj["_variant"])
        brand_known = bool(ri["_brand"] and rj["_brand"])
        brand_ok = not brand_known or ri["_brand"] == rj["_brand"]
        key = (i, j)
        merged = False
        reason = None
        if shared and brand_ok and em_ok and not vc and sim >= 0.6 and jac >= 0.3:
            merged = try_union(i, j, "brand_model_code", 0.95 if (sim >= 0.85 and jac >= 0.6) else 0.9, fuzzy=True)
        elif em_ok and brand_ok and not vc and sim >= 0.95 and jac >= (0.85 if brand_known else 0.9) and len(_tokset(ta)) >= (4 if brand_known else 6) \
                and not (ri["_codes"] and rj["_codes"] and not shared):
            merged = try_union(i, j, "title_similarity", round(min(0.9, 0.5 + 0.4 * jac), 2), fuzzy=True)
        if merged:
            continue
        if _blocked.get((i, j)):
            reason = _blocked[(i, j)]
        if sim >= 0.8 or (shared and sim >= 0.6):
            reason = reason or (("variant_differs: " + vc) if vc else "entity_rules_reject" if not em_ok else "brand_mismatch" if not brand_ok
                                else "low_similarity")
            possible[key] = {"similarity": sim, "reason": reason}

    # C. assemble groups (held listings are not members: they are reported as variant conflicts of their tracked product)
    roots: Dict[int, List[int]] = defaultdict(list)
    for i in range(n):
        if not recs[i]["_conflict"]:
            roots[uf.find(i)].append(i)
    best_edge: Dict[int, Tuple[str, float]] = {}
    for i, j, basis, conf in edges:
        for k in (i, j):
            if k not in best_edge or conf > best_edge[k][1]:
                best_edge[k] = (basis, conf)
    groups: List[Dict[str, Any]] = []
    tids_in_groups = set()
    for root, idxs in sorted(roots.items()):
        stores = {recs[k]["domain"] for k in idxs}
        tracked_ids = sorted({recs[k]["tracked_id"] for k in idxs if recs[k].get("tracked_id") is not None})
        if len(stores) < 2 and not tracked_ids:
            continue
        groups.append({"root": root, "idxs": idxs, "tracked_ids": tracked_ids})
        tids_in_groups.update(tracked_ids)
    conflicts: List[Tuple[int, Optional[int], str]] = []
    for i, r in enumerate(recs):
        if r["_conflict"]:
            conflicts.append((i, r.get("tracked_id"), r["_conflict"]))
    for tid in sorted({t for _, t, _ in conflicts if t is not None} - tids_in_groups):
        groups.append({"root": None, "idxs": [], "tracked_ids": [tid]})          # a tracked product whose listings were all held
    pairs = [(i, j, info) for (i, j), info in sorted(possible.items()) if uf.find(i) != uf.find(j)]
    return {"groups": groups, "best_edge": best_edge, "pairs": pairs, "conflicts": conflicts, "recs": recs}


def _slim(r: Dict[str, Any]) -> Dict[str, Any]:
    return {"domain": r["domain"], "product_key": r["product_key"], "title": r.get("own_title") or r.get("title"), "url": r.get("url"),
            "price": r.get("price"), "currency": r.get("currency"), "currency_display": r.get("currency_display"),
            "store_archive": r.get("path")}


def _hash8(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:8]


def _group_key(recs: List[Dict[str, Any]], tracked_ids: List[int]) -> Tuple[str, Optional[str], Optional[str]]:
    if tracked_ids:
        return f"tracked-{tracked_ids[0]}", None, None
    gt = Counter(clean_gtin(r.get("gtin")) for r in recs if clean_gtin(r.get("gtin")))
    if gt:
        g = sorted(gt.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        return f"gtin-{g}", g, None
    mp = Counter(clean_mpn(r.get("mpn")) for r in recs if clean_mpn(r.get("mpn")))
    if mp:
        m = sorted(mp.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        return f"mpn-{m[:30].lower()}", None, m
    anchor = sorted(recs, key=lambda r: (_parse(r.get("first_seen")) or datetime.max.replace(tzinfo=timezone.utc), r["domain"], r["product_key"]))[0]
    common = set.intersection(*[r["_codes"] for r in recs]) if all(r["_codes"] for r in recs) else set()
    brand = next((r["_brand"] for r in recs if r["_brand"]), None) or ""
    head = "-".join(x for x in (re.sub(r"[^a-z0-9]+", "", brand)[:12], sorted(common)[0][:16] if common else "") if x) or title_slug(anchor.get("title"), 24)
    return f"{head[:30]}-{_hash8(anchor['domain'] + anchor['product_key'])}", None, None


# ----------------------------------------------------------------------------- writing
def _price_table(members: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = [{"domain": m["domain"], "price": m["latest_price"], "original_price": m.get("original_price"), "currency": m["currency"],
             "currency_display": m.get("currency_display"), "currency_note": m.get("currency_note"),
             "price_status": m.get("price_status") or ("excluded" if m.get("excluded_latest") else None),
             "excluded_reason": (m.get("excluded_latest") or {}).get("reason"),
             "read_at": m["read_at"], "in_stock": m.get("in_stock"), "url": m["url"], "match_basis": m["match_basis"], "confidence": m["confidence"]}
            for m in members]
    return sorted(rows, key=lambda r: (str(r["currency"] or "~"), r["price"] is None, r["price"] if r["price"] is not None else 0, r["domain"]))


_CSV_COLS = ["domain", "price", "original_price", "currency", "currency_display", "currency_note", "price_status", "excluded_reason",
             "read_at", "in_stock", "url", "match_basis", "confidence"]


def _csv(rows: List[Dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=_CSV_COLS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c) for c in _CSV_COLS})
    return buf.getvalue().encode("utf-8")


def _gdir(groups_root: Path, key: str) -> Path:
    d = Path(groups_root) / key
    if len(str(d)) + len("/group.json") > MAX_PATH:
        d = Path(groups_root) / hashlib.sha1(key.encode()).hexdigest()[:16]
    return d


def write_groups(data_dir: Path, rebuilt: Dict[str, Any], tracked: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    data_dir = Path(data_dir)
    groups_root = data_dir / "product_groups"
    groups_root.mkdir(parents=True, exist_ok=True)
    recs = rebuilt["recs"]
    best_edge = rebuilt["best_edge"]

    # 1. every group's key first (pairs and conflicts refer to groups by key)
    planned = []
    used_keys = set()
    for g in rebuilt["groups"]:
        members_recs = [recs[i] for i in g["idxs"]]
        if members_recs:
            key, g14, mpn = _group_key(members_recs, g["tracked_ids"])
        else:
            key, g14, mpn = f"tracked-{g['tracked_ids'][0]}", None, None
        if key in used_keys:
            key = f"{key}-{_hash8(str(g['root']) + str(g['tracked_ids']))}"
        used_keys.add(key)
        planned.append((g, key, g14, mpn))
    member_group = {i: key for g, key, _, _ in planned for i in g["idxs"]}
    tid_group = {tid: key for g, key, _, _ in planned for tid in g["tracked_ids"]}

    # 2. every possible match and held listing, once, in one list
    entries: List[Dict[str, Any]] = []
    group_poss: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    group_conf: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for i, j, info in rebuilt["pairs"]:
        gi, gj = member_group.get(i), member_group.get(j)
        if gi and gi == gj:
            continue
        ents = sorted({x for x in (gi, gj) if x})
        entries.append({"kind": "pair", "a": _slim(recs[i]), "b": _slim(recs[j]), "similarity": info["similarity"], "reason": info["reason"], "groups": ents})
        if gi:
            group_poss[gi].append({**_slim(recs[j]), "kind": "pair", "similarity": info["similarity"], "reason": info["reason"]})
        if gj:
            group_poss[gj].append({**_slim(recs[i]), "kind": "pair", "similarity": info["similarity"], "reason": info["reason"]})
    for i, tid, reason in rebuilt["conflicts"]:
        gk = tid_group.get(tid) if tid is not None else None
        entries.append({"kind": "variant_conflict", "a": _slim(recs[i]), "b": None, "similarity": None, "reason": reason,
                        "groups": [gk] if gk else []})
        if gk:
            group_conf[gk].append({**_slim(recs[i]), "reason": reason})

    index_rows: List[Dict[str, Any]] = []
    conflict_total = 0
    for g, key, g14, mpn in planned:
        idxs = g["idxs"]
        members_recs = [recs[i] for i in idxs]
        tid = g["tracked_ids"][0] if g["tracked_ids"] else None
        trk = tracked.get(tid) if tid is not None else None
        members = []
        for i in sorted(idxs, key=lambda k: (recs[k]["domain"], recs[k]["product_key"])):
            r = recs[i]
            basis, conf = best_edge.get(i, ("tracked_listing" if r.get("tracked_id") is not None else "anchor", 1.0))
            members.append({
                "domain": r["domain"], "product_key": r["product_key"], "title": r.get("own_title"), "title_source": r.get("title_source"),
                "url": r.get("url"),
                "match_basis": basis, "confidence": conf, "variant": r["_variant"] or None, "latest_price": r.get("price"),
                "original_price": r.get("original_price"), "currency": r.get("currency"), "currency_display": r.get("currency_display"),
                "currency_note": r.get("currency_note"), "price_status": r.get("price_status"), "excluded_latest": r.get("excluded_latest"),
                "in_stock": r.get("in_stock"), "read_at": r.get("read_at"), "store_archive": f"../../{r['path']}",
            })
        titles = Counter(m["title"] for m in members if m["title"])
        title = (trk or {}).get("title") or (sorted(titles.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[0][0] if titles else key)
        variant: Dict[str, Any] = {}
        for r in members_recs:
            variant.update(r["_variant"])
        variant = {k: v for k, v in variant.items() if k not in ("color_conflict", "color_source")}
        poss_clean = []
        seen_p = set()
        for p in group_poss.get(key, []):
            k = (p["domain"], p["product_key"], p.get("reason"))
            if k not in seen_p:
                seen_p.add(k)
                poss_clean.append({**p, "store_archive": f"../../{p['store_archive']}" if p.get("store_archive") else None})
        conf_list = []
        for c in group_conf.get(key, []):
            conf_list.append({**c, "store_archive": f"../../{c['store_archive']}" if c.get("store_archive") else None})
        conflict_total += len(conf_list)
        table = _price_table(members)
        last = max((m["read_at"] for m in members if m["read_at"]), key=lambda t: _parse(t) or datetime.min.replace(tzinfo=timezone.utc), default=None)
        titles_members = [m for m in members]
        doc = {
            "schema_version": SCHEMA_VERSION, "key": key, "status": "active", "title": title,
            "brand": (trk or {}).get("brand") or next((r["_brand"] for r in members_recs if r["_brand"]), None),
            "gtin": g14 or (trk or {}).get("gtin"), "mpn": mpn or (trk or {}).get("mpn"), "variant": variant or None,
            "tracked_product_id": tid, "tracked_folder": (f"../../products/{trk['folder']}" if trk else None),
            "store_count": len({m["domain"] for m in titles_members}), "member_count": len(members), "members": members,
            "variant_conflicts": conf_list, "possible_matches": poss_clean, "price_table": table, "last_read_at": last, "updated_at": now_iso(),
        }
        gdir = _gdir(groups_root, key)
        write_json_if_changed(gdir / "group.json", doc)
        csv_path = gdir / "prices.csv"
        data = _csv(table)
        try:
            same = csv_path.read_bytes() == data
        except OSError:
            same = False
        if not same:
            atomic_write_bytes(csv_path, data)
        index_rows.append({"key": key, "folder": gdir.name, "title": title, "brand": doc["brand"], "store_count": doc["store_count"],
                           "member_count": len(members), "basis": sorted({m["match_basis"] for m in members}), "tracked_product_id": tid,
                           "possible_matches": len(poss_clean), "variant_conflicts": len(conf_list), "last_read_at": last})
        if trk:                                                  # link from the tracked product's own folder to its group (one small file, rewritten only if changed)
            pf = data_dir / "products" / trk["folder"]
            if pf.is_dir():
                write_json_if_changed(pf / "product_group.json", {
                    "schema_version": SCHEMA_VERSION, "group_key": key, "group_folder": f"../../product_groups/{gdir.name}",
                    "store_count": doc["store_count"], "updated_at": now_iso()})
    used_dirs = {_gdir(groups_root, key).name for _, key, _, _ in planned}
    superseded = 0
    for d in groups_root.iterdir():                              # groups that existed before and are gone now: mark superseded, keep the files
        if d.is_dir() and d.name not in used_dirs:
            old = read_json(d / "group.json", None)
            if isinstance(old, dict) and old.get("status") != "superseded":
                old["status"] = "superseded"
                old["superseded_at"] = now_iso()
                write_json_if_changed(d / "group.json", old)
                superseded += 1
    index_rows.sort(key=lambda r: (-r["store_count"], r["key"]))
    entries.sort(key=lambda e: (e["kind"], e["a"]["domain"], e["a"]["product_key"], (e["b"] or {}).get("domain") or "", (e["b"] or {}).get("product_key") or "", e["reason"] or ""))
    total = len(entries)
    cap = 5000
    write_json_if_changed(groups_root / "possible_matches.json", {
        "schema_version": SCHEMA_VERSION, "total": total, "shown": min(total, cap),
        "variant_conflicts": sum(1 for e in entries if e["kind"] == "variant_conflict"), "pairs": entries[:cap], "updated_at": now_iso()})
    write_json_if_changed(groups_root / "INDEX.json", {
        "schema_version": SCHEMA_VERSION, "group_count": len(index_rows), "possible_matches": total, "variant_conflicts": conflict_total,
        "groups": index_rows, "updated_at": now_iso()})
    rd = groups_root / "README.md"
    if not rd.exists() or rd.read_text(encoding="utf-8", errors="replace") != README_TEXT:
        atomic_write_bytes(rd, README_TEXT.encode("utf-8"))
    return {"groups": len(index_rows), "possible_matches": total, "variant_conflicts": conflict_total, "superseded": superseded}


def rebuild_groups(data_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Read store_archive + tracked product folders, match, and (re)write product_groups. Idempotent."""
    if data_dir is None:
        from app.core.config import settings
        data_dir = Path(settings.DATA_DIR)
    data_dir = Path(data_dir)
    tracked = load_tracked(data_dir / "products")
    recs = load_records(data_dir / "store_archive", tracked)
    rebuilt = build_groups(recs)
    res = write_groups(data_dir, rebuilt, tracked)
    res["records"] = len(recs)
    return res
