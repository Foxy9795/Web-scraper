"""Automatic parcel weight and size of a product, read from what the stores themselves publish. No guessing from the title, no weight box the user must fill in.

Per store page, in this order (the first source that states a weight wins for that store):
  1. Shopify product data: variants[].grams (or .weight in grams from /products/<handle>.js). 0 means "not stated" (Shopify's default), and a suspiciously round
     value (500 g, 1000 g ...) is kept but flagged `round_default` and only used when nothing better exists.
  2. JSON-LD: Product.weight (QuantitativeValue) or an additionalProperty named like weight.
  3. Spec tables / detail bullets: Item / Package / Shipping weight, Amazon "Product Dimensions: 15 x 7 x 1 cm; 187 Grams", Walmart "Assembled Product Weight".
  4. Dimensions (only the size, for volumetric weight).
Units g / kg / lb / oz are converted to kg. A package or shipping weight is preferred over an item weight. Across stores the median of the chosen values is used;
when the stores disagree by more than 25% the status is "conflicting" (the median is still given, with the spread, and the page says so). A product no store states
a weight for has status "not_stated": the fees that need a weight then say so (nothing is filled in).

Chargeable weight = max(actual kg, L x W x H cm / dim_divisor) with the forwarder's / courier's own divisor.
The result is kept in the product_weights table and in the archive's weight.json (every candidate with its source).
"""
from __future__ import annotations

import gzip
import json
import logging
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bs4 import BeautifulSoup

logger = logging.getLogger("pricehound.weight")

CONFLICT_SPREAD = 0.25
FRESH_SECONDS = 7 * 86400
_ROUND_GRAMS = {50, 100, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 3000, 5000}

_UNIT_KG = {"kg": 1.0, "kgs": 1.0, "kilogram": 1.0, "kilograms": 1.0, "kilo": 1.0, "g": 0.001, "gm": 0.001, "gms": 0.001, "gram": 0.001, "grams": 0.001,
            "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237, "oz": 0.028349523, "ounce": 0.028349523, "ounces": 0.028349523}
_WEIGHT_RE = re.compile(r"(\d{1,6}(?:[.,]\d+)?)\s*(kilograms?|kgs?|kilo|grams?|gms?|g|pounds?|lbs?|ounces?|oz)\b", re.I)
_DIM_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:x|×|\*|by)\s*(\d+(?:[.,]\d+)?)\s*(?:x|×|\*|by)\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m|in(?:ch(?:es)?)?|\"|inches)?", re.I)
_UNIT_CM = {"mm": 0.1, "cm": 1.0, "m": 100.0, "in": 2.54, "inch": 2.54, "inches": 2.54, '"': 2.54}
_SKIP_LABEL = re.compile(r"capacity|max(?:imum)?|limit|load|supports?|recommended|up to|rated|tolerance|per\s|gross vehicle", re.I)
_PACKAGE_LABEL = re.compile(r"package|shipping|parcel|boxed|gross|carton|packed", re.I)
_ITEM_LABEL = re.compile(r"weight|mass", re.I)
_DIM_LABEL = re.compile(r"dimension|size|measure", re.I)


def parse_weight_kg(text: Any) -> Optional[float]:
    """The first weight written in `text` (g / kg / lb / oz) in kg, or None. Rejects non-positive and absurd (over 500 kg) values."""
    m = _WEIGHT_RE.search(str(text or ""))
    if not m:
        return None
    n = float(m.group(1).replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", m.group(1)) else m.group(1).replace(",", ""))
    kg = n * _UNIT_KG[m.group(2).lower()]
    return round(kg, 3) if 0 < kg < 500 else None


def parse_dims_cm(text: Any) -> Optional[List[float]]:
    """[L, W, H] in cm from "10 x 5 x 3 cm" (mm / cm / m / in), longest first; a number set with no unit is not trusted (None)."""
    m = _DIM_RE.search(str(text or ""))
    if not m or not m.group(4):
        return None
    factor = _UNIT_CM.get(m.group(4).lower())
    if not factor:
        return None
    dims = sorted((float(m.group(i).replace(",", ".")) * factor for i in (1, 2, 3)), reverse=True)
    return [round(d, 1) for d in dims] if all(0 < d < 400 for d in dims) else None


def chargeable_kg(weight_kg: Optional[float], dims_cm: Optional[List[float]], dim_divisor: Optional[float]) -> Tuple[Optional[float], Dict[str, Any]]:
    """max(actual, L*W*H/divisor). Returns (kg or None, how it was worked out)."""
    if not weight_kg:
        return None, {"reason": "weight not known"}
    info: Dict[str, Any] = {"actual_kg": weight_kg}
    if dims_cm and dim_divisor and len(dims_cm) == 3:
        vol = round(dims_cm[0] * dims_cm[1] * dims_cm[2] / float(dim_divisor), 3)
        info.update({"volumetric_kg": vol, "dim_divisor": dim_divisor, "dims_cm": dims_cm})
        return round(max(weight_kg, vol), 3), info
    info["volumetric_kg"] = None
    return round(weight_kg, 3), info


# ── per-page extraction ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _cand(kg: Optional[float], kind: str, source: str, raw: Any, **extra: Any) -> Optional[Dict[str, Any]]:
    if not kg:
        return None
    return {"kg": kg, "kind": kind, "source": source, "raw": str(raw)[:90], **extra}


def from_shopify_product(product: Dict[str, Any], *, variant_id: Optional[int] = None) -> Dict[str, Any]:
    """Weight of the variant a cart would use (the first available one, or `variant_id`) from products/<handle>.js or .json. Grams 0 / missing = not stated."""
    variants = [v for v in (product.get("variants") or []) if isinstance(v, dict)]
    if not variants:
        return {"candidates": [], "dims": None}
    chosen = next((v for v in variants if variant_id and v.get("id") == variant_id), None) or next((v for v in variants if v.get("available")), variants[0])
    grams = chosen.get("grams")
    if grams in (None, 0, "0"):
        grams = chosen.get("weight") if str(chosen.get("weight_unit") or "g").lower() in ("g", "") else None
        if grams in (None, 0, "0") and chosen.get("weight_unit") in ("kg", "lb", "oz") and chosen.get("weight"):
            kg = float(chosen["weight"]) * _UNIT_KG[chosen["weight_unit"]]
            c = _cand(round(kg, 3), "package", "shopify_variant", f"{chosen['weight']} {chosen['weight_unit']}")
            return {"candidates": [c] if c else [], "dims": None}
    try:
        g = float(grams or 0)
    except (TypeError, ValueError):
        g = 0.0
    if g <= 0:
        return {"candidates": [], "dims": None, "note": "Shopify variant weight is 0 (not stated)"}
    c = _cand(round(g / 1000, 3), "package", "shopify_variant", f"{g:g} g", round_default=int(g) in _ROUND_GRAMS and g == int(g))
    return {"candidates": [c] if c else [], "dims": None}


def _iter_jsonld(soup: BeautifulSoup) -> Iterable[Dict[str, Any]]:
    def walk(node: Any):
        if isinstance(node, list):
            for x in node:
                yield from walk(x)
        elif isinstance(node, dict):
            yield node
            for v in node.values():
                if isinstance(v, (dict, list)):
                    yield from walk(v)
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        try:
            yield from walk(json.loads(tag.string or tag.get_text() or "null"))
        except ValueError:
            continue


def _quantity_kg(value: Any) -> Optional[float]:
    if isinstance(value, dict):
        num = value.get("value", value.get("@value"))
        unit = str(value.get("unitCode") or value.get("unitText") or "").lower()
        unit = {"grm": "g", "kgm": "kg", "lbr": "lb", "onz": "oz"}.get(unit, unit)
        if num is not None and unit in _UNIT_KG:
            try:
                kg = float(str(num).replace(",", ".")) * _UNIT_KG[unit]
                return round(kg, 3) if 0 < kg < 500 else None
            except ValueError:
                return None
        return parse_weight_kg(f"{num} {unit}") if num is not None else None
    return parse_weight_kg(value)


def from_jsonld(soup: BeautifulSoup) -> Dict[str, Any]:
    cands, dims = [], None
    for node in _iter_jsonld(soup):
        if "weight" in node:
            c = _cand(_quantity_kg(node["weight"]), "item", "jsonld", node["weight"])
            if c:
                cands.append(c)
        props = node.get("additionalProperty")
        for p in props if isinstance(props, list) else [props] if isinstance(props, dict) else []:
            name = str(p.get("name") or "")
            if _ITEM_LABEL.search(name) and not _SKIP_LABEL.search(name):
                c = _cand(_quantity_kg(p.get("value")) or parse_weight_kg(f"{p.get('value')} {p.get('unitText') or p.get('unitCode') or ''}"),
                          "package" if _PACKAGE_LABEL.search(name) else "item", "jsonld", f"{name}: {p.get('value')}")
                if c:
                    cands.append(c)
            elif _DIM_LABEL.search(name) and dims is None:
                dims = parse_dims_cm(p.get("value"))
    return {"candidates": cands, "dims": dims}


def _label_value_pairs(soup: BeautifulSoup) -> Iterable[Tuple[str, str]]:
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) >= 2:
            yield cells[0], " ".join(cells[1:])
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd is not None:
            yield dt.get_text(" ", strip=True), dd.get_text(" ", strip=True)
    for li in soup.find_all("li"):
        bold = li.find("span", class_=re.compile("a-text-bold"))        # Amazon detail bullets: <span bold>Item Weight :</span> <span>1.2 Kilograms</span>
        if bold is not None:
            label = bold.get_text(" ", strip=True)
            yield label, li.get_text(" ", strip=True).replace(label, "", 1)
            continue
        text = li.get_text(" ", strip=True)
        if ":" in text and len(text) < 240:
            label, _, value = text.partition(":")
            yield label, value


def from_spec_tables(soup: BeautifulSoup) -> Dict[str, Any]:
    cands, dims = [], None
    for label, value in _label_value_pairs(soup):
        label = re.sub(r"[\s\u200e\u200f:]+", " ", label).strip()
        value = re.sub(r"[\u200e\u200f]", "", value).strip()
        if not label or len(label) > 60 or not value:
            continue
        if _DIM_LABEL.search(label) and not _SKIP_LABEL.search(label):
            d = parse_dims_cm(value)
            if d and (dims is None or _PACKAGE_LABEL.search(label)):
                dims = d
            if ";" in value or _ITEM_LABEL.search(value):        # "15.2 x 7.6 x 0.8 cm; 187 Grams" carries the weight too
                c = _cand(parse_weight_kg(value.split(";", 1)[1] if ";" in value else value), "package" if _PACKAGE_LABEL.search(label) else "item", "spec_table", f"{label}: {value}")
                if c:
                    cands.append(c)
            continue
        if _ITEM_LABEL.search(label) and not _SKIP_LABEL.search(label):
            c = _cand(parse_weight_kg(value), "package" if _PACKAGE_LABEL.search(label) else "item", "spec_table", f"{label}: {value}")
            if c:
                cands.append(c)
    return {"candidates": cands, "dims": dims}


def extract_from_html(html: str) -> Dict[str, Any]:
    """{candidates[], dims_cm, source_order_used}: the weight candidates one page states, in the documented order of trust."""
    if not html or len(html) < 100:
        return {"candidates": [], "dims": None}
    soup = BeautifulSoup(html, "html.parser")
    found: List[Dict[str, Any]] = []
    dims = None
    for fn in (from_jsonld, from_spec_tables):
        r = fn(soup)
        found.extend(r["candidates"])
        dims = dims or r["dims"]
    return {"candidates": found, "dims": dims}


# ── choosing and combining ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
_SOURCE_RANK = {"shopify_variant": 0, "jsonld": 1, "spec_table": 2, "specs_cache": 3}


def best_for_store(cands: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """One candidate per store: not a flagged round default when another exists, then by source order, then package before item."""
    if not cands:
        return None
    return sorted(cands, key=lambda c: (bool(c.get("round_default")), 0 if c["kind"] == "package" else 1, _SOURCE_RANK.get(c["source"], 9)))[0]


def aggregate(per_store: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """per_store: {store: {"candidates": [...], "dims": [...]}} -> the product's weight.
    {weight_kg, weight_kind, dims_cm, source, status ok|conflicting|not_stated, spread_pct, stores: {store: chosen}, reason}."""
    chosen: Dict[str, Dict[str, Any]] = {}
    for store, data in per_store.items():
        best = best_for_store(data.get("candidates") or [])
        if best:
            chosen[store] = best
    if not chosen:
        dims = next((d["dims"] for d in per_store.values() if d.get("dims")), None)
        return {"weight_kg": None, "weight_kind": None, "dims_cm": dims, "source": None, "status": "not_stated", "spread_pct": None, "stores": {},
                "reason": "no store page or spec table states a weight"}
    unflagged = {s: c for s, c in chosen.items() if not c.get("round_default")}
    pool = unflagged or chosen
    packages = {s: c for s, c in pool.items() if c["kind"] == "package"}
    pool = packages or pool                       # a package weight beats an item weight when any store states one
    kgs = sorted(c["kg"] for c in pool.values())
    median = round(statistics.median(kgs), 3)
    spread = round((kgs[-1] - kgs[0]) / median * 100, 1) if len(kgs) > 1 and median else 0.0
    kind = "package" if packages else "item"
    nearest = min(pool.items(), key=lambda kv: abs(kv[1]["kg"] - median))
    pkg_dims = next((d["dims"] for s, d in per_store.items() if d.get("dims") and s in pool), None) or next((d["dims"] for d in per_store.values() if d.get("dims")), None)
    return {"weight_kg": median, "weight_kind": kind, "dims_cm": pkg_dims,
            "source": f"{nearest[1]['source']} ({nearest[0]})" + (f", median of {len(kgs)} stores" if len(kgs) > 1 else ""),
            "status": "conflicting" if spread > CONFLICT_SPREAD * 100 else "ok", "spread_pct": spread,
            "stores": {s: {k: c[k] for k in ("kg", "kind", "source", "raw")} | ({"round_default": True} if c.get("round_default") else {}) for s, c in chosen.items()},
            "reason": None if spread <= CONFLICT_SPREAD * 100 else f"stores state {kgs[0]:g}-{kgs[-1]:g} kg: {spread:g}% apart"}


# ── collecting from the data we already hold (and, when asked, one cheap public call per Shopify store) ──────────────────────────────────────────
def _archived_pages(product_dir: Path, store_dir: str) -> List[str]:
    folder = product_dir / "stores" / store_dir / "pages"
    out = []
    for f in sorted(folder.glob("*.html.gz"), reverse=True)[:2] if folder.is_dir() else []:
        try:
            out.append(gzip.decompress(f.read_bytes()).decode("utf-8", errors="ignore"))
        except OSError:
            continue
    return out


def _specs_cache_candidates(product_id: int) -> List[Dict[str, Any]]:
    from app.services.product_archive import _load_specs_cache_entry
    cands = []
    for sp in ((_load_specs_cache_entry(product_id) or {}).get("specs") or []):
        if isinstance(sp, dict) and "weight" in str(sp.get("name") or sp.get("key") or "").lower() and not _SKIP_LABEL.search(str(sp.get("name") or "")):
            raw = sp.get("value") if "value" in sp else sp.get("values")
            for val in raw if isinstance(raw, list) else [raw]:
                c = _cand(parse_weight_kg(val), "package" if _PACKAGE_LABEL.search(str(sp.get("name") or "")) else "item", "specs_cache", f"{sp.get('name')}: {val}")
                if c:
                    cands.append(c)
    return cands


async def fetch_shopify_weight(session: Any, url: str) -> Optional[Dict[str, Any]]:
    """One public GET of <store>/products/<handle>.js (the call the cart quote makes anyway). None when the store is not Shopify or did not answer."""
    from app.services.store_delivery import _handle, _origin, _TIMEOUT
    handle = _handle(url)
    if not handle:
        return None
    r = await session.get(f"{_origin(url)}/products/{handle}.js", timeout=_TIMEOUT, headers={"Accept": "application/json"})
    if r.status_code != 200 or not r.text.lstrip().startswith("{"):
        return None
    return from_shopify_product(r.json())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def collect_product_weight(db: Any, product_id: int, *, fetch: bool = False) -> Dict[str, Any]:
    """Work out and save the weight of one product. `fetch` also reads each Shopify store's public product data (cheap, one GET each); without it only the
    archived pages and spec cache are used. Never raises: a failure leaves the previous stored weight."""
    from sqlalchemy import select
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.services import product_archive as pa
    rows = (await db.execute(select(StoreProduct, Store).join(Store, Store.id == StoreProduct.store_id).where(StoreProduct.product_id == product_id))).all()
    per_store: Dict[str, Dict[str, Any]] = {}
    root = pa.archive_root()
    pdir = next((p for p in root.iterdir() if p.is_dir() and p.name.startswith(f"{product_id}-")), None) if root.is_dir() else None
    session = None
    if fetch:
        from curl_cffi.requests import AsyncSession
        from app.scraper.browser_identity import CHROME_TARGET
        session = AsyncSession(impersonate=CHROME_TARGET)
    try:
        for sp, store in rows:
            data: Dict[str, Any] = {"candidates": [], "dims": None}
            if session is not None:
                try:
                    shop = await fetch_shopify_weight(session, sp.url or "")
                    if shop:
                        data["candidates"].extend(shop["candidates"])
                except Exception as exc:
                    logger.debug("shopify weight of %s: %s", sp.url, type(exc).__name__)
            if pdir is not None and not data["candidates"]:
                for html in _archived_pages(pdir, pa.store_dirname(store.domain)):
                    r = extract_from_html(html)
                    data["candidates"].extend(r["candidates"])
                    data["dims"] = data["dims"] or r["dims"]
                    if data["candidates"]:
                        break
            per_store[store.domain or str(sp.id)] = data
    finally:
        if session is not None:
            await session.close()
    cache = _specs_cache_candidates(product_id)
    if cache:
        per_store["specs"] = {"candidates": cache, "dims": None}
    result = aggregate(per_store)
    result["updated_at"] = _now()
    await save_product_weight(db, product_id, result, per_store, pdir)
    return result


async def save_product_weight(db: Any, product_id: int, result: Dict[str, Any], per_store: Dict[str, Any], pdir: Optional[Path] = None) -> None:
    from app.models.delivery_quote import ProductWeight
    row = await db.get(ProductWeight, product_id)
    if row is None:
        row = ProductWeight(product_id=product_id)
        db.add(row)
    row.weight_kg, row.weight_kind, row.source, row.status, row.spread_pct = result["weight_kg"], result["weight_kind"], result["source"], result["status"], result["spread_pct"]
    row.dims_cm_json = json.dumps(result["dims_cm"]) if result.get("dims_cm") else None
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    if pdir is not None:
        try:
            from app.services import product_archive as pa
            with pa._IO_LOCK:
                old = pa.read_json(pdir / "weight.json", {}) or {}
                pa.atomic_write_json(pdir / "weight.json", {**old, "schema_version": pa.SCHEMA_VERSION, **{k: result.get(k) for k in (
                    "weight_kg", "weight_kind", "dims_cm", "source", "status", "spread_pct", "reason", "stores")},
                    "per_store_candidates": {s: d.get("candidates") for s, d in per_store.items()}, "weight_updated_at": result["updated_at"]})
        except Exception:
            logger.debug("weight.json not written", exc_info=True)


async def stored_weight(db: Any, product_id: int) -> Dict[str, Any]:
    """The saved weight (no network). status not_stated + reason when none was ever worked out."""
    from app.models.delivery_quote import ProductWeight
    row = await db.get(ProductWeight, product_id)
    if row is None:
        return {"weight_kg": None, "weight_kind": None, "dims_cm": None, "source": None, "status": "not_stated", "spread_pct": None, "updated_at": None,
                "reason": "weight has not been read yet"}
    updated = row.updated_at if row.updated_at.tzinfo else row.updated_at.replace(tzinfo=timezone.utc)
    return {"weight_kg": row.weight_kg, "weight_kind": row.weight_kind, "dims_cm": json.loads(row.dims_cm_json) if row.dims_cm_json else None, "source": row.source,
            "status": row.status, "spread_pct": row.spread_pct, "updated_at": updated.isoformat(),
            "reason": None if row.weight_kg else "no store page or spec table states a weight"}


def is_stale(stored: Dict[str, Any]) -> bool:
    if not stored.get("updated_at"):
        return True
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(stored["updated_at"])).total_seconds() > FRESH_SECONDS
    except ValueError:
        return True
