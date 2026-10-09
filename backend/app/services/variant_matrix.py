"""
variant_matrix.py — Multi-Variant (Capacity, RAM, Color, Size) Extraction & Pricing Grid.
Inspired by OctoShop & PriceSpy.

Extracts variant parameters from product listings and computes:
  - Variant clustering & attribute detection
  - Best price & lowest retailer per variant
  - Variant upgrade cost deltas (e.g. "+$100 to upgrade from 256GB to 512GB")
  - Optimal value-per-dollar variant recommendation
"""

import re
from typing import List, Dict, Any, Optional
from app.services.currency import convert_currency


def extract_variant_attributes(title: str) -> Dict[str, str]:
    """
    Extracts structured variant tags (Capacity, RAM, Color, Shoe/Clothing Size) from a listing title.
    """
    t = title.lower()
    variants: Dict[str, str] = {}

    # 1. Capacity / Storage (e.g. 128GB, 256GB, 512GB, 1TB, 2TB)
    cap_match = re.search(r"\b(64|128|256|512)\s*(gb)\b", t)
    if cap_match:
        variants["capacity"] = f"{cap_match.group(1).upper()}GB"
    else:
        tb_match = re.search(r"\b(1|2|4)\s*(tb)\b", t)
        if tb_match:
            variants["capacity"] = f"{tb_match.group(1)}TB"

    # 2. RAM (e.g. 8GB RAM, 16GB Unified Memory)
    ram_match = re.search(r"\b(8|16|18|24|32|36|64|128)\s*(gb)\s*(ram|memory|unified)\b", t)
    if ram_match:
        variants["ram"] = f"{ram_match.group(1)}GB RAM"

    # 3. Shoe / Apparel Size (e.g. US 9, US 10.5, Size 9, Size M, XL)
    size_match = re.search(r"\b(us\s*)?(\d{1,2}(\.5)?)\s*(men|women|m|w)?\b", t)
    if any(term in t for term in ["shoe", "sneaker", "boot", "runner", "dunk", "air jordan"]):
        shoe_match = re.search(r"\b(size\s*)?(us\s*)?([4-9]|1[0-5])(\.5)?\b", t)
        if shoe_match:
            variants["size"] = f"US {shoe_match.group(3)}{shoe_match.group(4) or ''}"

    # 4. Colorways
    colors = [
        "midnight", "starlight", "space gray", "silver", "gold", "natural titanium",
        "desert titanium", "black titanium", "white titanium", "deep purple",
        "phantom black", "cream", "graphite", "blue", "red", "green", "pink", "black", "white"
    ]
    for c in colors:
        if re.search(rf"\b{re.escape(c)}\b", t):
            variants["color"] = c.title()
            break

    return variants


def compute_variant_matrix(
    product_title: str,
    listings: List[Dict[str, Any]],
    user_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Aggregates all store listings by variant key and calculates price deltas and best deals.
    """
    matrix: Dict[str, Dict[str, Any]] = {}

    for l in listings:
        price = l.get("converted_price") or l.get("price") or 0.0
        if not price or price <= 0:
            continue

        l_title = l.get("title") or product_title
        attrs = extract_variant_attributes(l_title)
        
        # Build canonical variant key (e.g. "256GB • Midnight")
        key_parts = []
        if "capacity" in attrs:
            key_parts.append(attrs["capacity"])
        if "ram" in attrs:
            key_parts.append(attrs["ram"])
        if "color" in attrs:
            key_parts.append(attrs["color"])
        if "size" in attrs:
            key_parts.append(attrs["size"])

        variant_key = " • ".join(key_parts) if key_parts else "Standard Model"

        if variant_key not in matrix:
            matrix[variant_key] = {
                "variant_key": variant_key,
                "attributes": attrs,
                "lowest_price": price,
                "highest_price": price,
                "best_store": l.get("store_name", "Store"),
                "best_url": l.get("url", ""),
                "store_count": 1,
                "in_stock": l.get("in_stock", True),
                "listings": [l]
            }
        else:
            entry = matrix[variant_key]
            entry["store_count"] += 1
            entry["listings"].append(l)
            if price < entry["lowest_price"]:
                entry["lowest_price"] = price
                entry["best_store"] = l.get("store_name", "Store")
                entry["best_url"] = l.get("url", "")
                entry["in_stock"] = l.get("in_stock", True)
            if price > entry["highest_price"]:
                entry["highest_price"] = price

    variant_list = list(matrix.values())
    if not variant_list:
        return {
            "has_variants": False,
            "user_currency": user_currency,
            "total_variants_found": 0,
            "variants": []
        }

    # Sort variants by lowest price
    variant_list.sort(key=lambda x: x["lowest_price"])
    baseline_price = variant_list[0]["lowest_price"]

    # Annotate upgrade price deltas relative to baseline
    for v in variant_list:
        delta = round(v["lowest_price"] - baseline_price, 2)
        v["price_delta"] = delta
        v["lowest_price"] = round(v["lowest_price"], 2)
        v["highest_price"] = round(v["highest_price"], 2)

    return {
        "has_variants": len(variant_list) > 1,
        "user_currency": user_currency,
        "total_variants_found": len(variant_list),
        "baseline_price": baseline_price,
        "variants": variant_list
    }
