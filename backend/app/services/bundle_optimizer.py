import logging
from collections import defaultdict
from typing import Dict, Any, List
from app.models.product_group import ProductGroup
from app.models.product import Product
from app.services.currency import convert_currency

logger = logging.getLogger("pricehound.service.bundle_optimizer")


def compute_bundle_pricing(
    group: ProductGroup,
    target_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Computes comprehensive basket optimization, single-store comparisons,
    total bundle landed cost, and budget health for a ProductGroup.
    """
    items_breakdown = []
    total_best_split = 0.0
    total_msrp = 0.0
    store_inventories: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "store_name": "",
        "store_domain": "",
        "items_available": 0,
        "total_cost": 0.0,
        "missing_items": [],
        "store_tier": "tier_b",
    })

    total_items_count = len(group.items)

    for item in group.items:
        prod = item.product
        qty = max(1, item.quantity or 1)

        best_price = None
        best_store_name = "N/A"
        best_store_domain = ""
        best_url = ""
        best_original_price = None
        in_stock = True
        available_listings_count = 0

        product_stores = {}
        unconverted_listings: List[Dict[str, Any]] = []   # priced in a currency with no exchange rate: shown in their own currency, not summed

        if prod and prod.listings:
            valid_listings = [
                l for l in prod.listings
                if l.current_price and l.current_price > 0
            ]
            available_listings_count = len(valid_listings)

            if valid_listings:
                # Find lowest converted price
                converted_listings = []
                for l in valid_listings:
                    c_price = convert_currency(l.current_price, l.currency, target_currency)
                    c_orig = convert_currency(l.original_price, l.currency, target_currency) if l.original_price else None
                    s_name = l.store.name if l.store else "Retailer"
                    s_domain = l.store.domain if l.store else ""
                    s_tier = l.store.tier.value if l.store else "tier_b"

                    if c_price is None:
                        unconverted_listings.append({
                            "store_name": s_name,
                            "store_domain": s_domain,
                            "url": l.url,
                            "native_price": l.current_price,
                            "native_currency": l.currency,
                        })
                        continue

                    converted_listings.append({
                        "listing_id": l.id,
                        "store_name": s_name,
                        "store_domain": s_domain,
                        "store_tier": s_tier,
                        "url": l.url,
                        "price": c_price,
                        "original_price": c_orig,
                        "in_stock": l.in_stock,
                    })

                    # Track for single-store basket computation
                    product_stores[s_domain] = {
                        "store_name": s_name,
                        "store_domain": s_domain,
                        "store_tier": s_tier,
                        "price": c_price * qty,
                        "url": l.url,
                        "in_stock": l.in_stock,
                    }

                if converted_listings:
                    converted_listings.sort(key=lambda x: x["price"])
                    cheapest = converted_listings[0]
                    best_price = cheapest["price"]
                    best_store_name = cheapest["store_name"]
                    best_store_domain = cheapest["store_domain"]
                    best_url = cheapest["url"]
                    best_original_price = cheapest["original_price"]
                    in_stock = cheapest["in_stock"]

        # If no store listing found, fallback gracefully
        unit_price = best_price if best_price is not None else 0.0
        item_total = unit_price * qty
        unit_msrp = best_original_price if best_original_price else unit_price
        item_msrp_total = unit_msrp * qty

        total_best_split += item_total
        total_msrp += item_msrp_total

        # Populate single-store tracker
        for s_domain, s_info in product_stores.items():
            store_inventories[s_domain]["store_name"] = s_info["store_name"]
            store_inventories[s_domain]["store_domain"] = s_domain
            store_inventories[s_domain]["store_tier"] = s_info["store_tier"]
            store_inventories[s_domain]["items_available"] += 1
            store_inventories[s_domain]["total_cost"] += s_info["price"]

        items_breakdown.append({
            "item_id": item.id,
            "product_id": prod.id if prod else item.product_id,
            "title": prod.title if prod else f"Product #{item.product_id}",
            "brand": prod.brand if prod else None,
            "category": prod.category if prod else "General",
            "image_url": prod.image_url if prod else None,
            "quantity": qty,
            "notes": item.notes,
            "unit_price": round(unit_price, 2),
            "total_price": round(item_total, 2),
            "unit_original_price": round(unit_msrp, 2) if unit_msrp else None,
            "best_store_name": best_store_name,
            "best_store_domain": best_store_domain,
            "best_url": best_url,
            "in_stock": in_stock,
            "available_listings_count": available_listings_count,
            "unconverted_listings": unconverted_listings,
        })

    # Finalize single-store basket comparisons
    single_store_baskets = []
    for s_domain, s_data in store_inventories.items():
        coverage_pct = round((s_data["items_available"] / max(1, total_items_count)) * 100, 1)
        price_diff = round(s_data["total_cost"] - total_best_split, 2)
        single_store_baskets.append({
            "store_name": s_data["store_name"],
            "store_domain": s_data["store_domain"],
            "store_tier": s_data["store_tier"],
            "items_available": s_data["items_available"],
            "total_items": total_items_count,
            "coverage_percent": coverage_pct,
            "has_full_coverage": s_data["items_available"] == total_items_count,
            "total_cost": round(s_data["total_cost"], 2),
            "price_difference_vs_split": price_diff,
            "price_difference_pct": round((price_diff / max(1.0, total_best_split)) * 100, 1) if total_best_split > 0 else 0.0,
        })

    # Sort single-store baskets: full coverage first, then lowest cost
    single_store_baskets.sort(key=lambda x: (-1 if x["has_full_coverage"] else 0, x["total_cost"]))

    # Calculate combined savings
    total_savings = max(0.0, total_msrp - total_best_split)
    total_savings_pct = round((total_savings / total_msrp) * 100, 1) if total_msrp > 0 else 0.0

    # Evaluate target budget health
    budget_info = None
    if group.target_budget and group.target_budget > 0:
        budget_val = group.target_budget
        diff = round(budget_val - total_best_split, 2)
        util_pct = round((total_best_split / budget_val) * 100, 1)
        if diff >= 0:
            status = "UNDER_BUDGET"
            label = f"Under budget by {format_currency(diff, target_currency)}"
            badge_color = "emerald"
        else:
            status = "OVER_BUDGET"
            label = f"Over budget by {format_currency(abs(diff), target_currency)}"
            badge_color = "rose"

        budget_info = {
            "target_budget": round(budget_val, 2),
            "current_total": round(total_best_split, 2),
            "remaining_budget": diff,
            "utilization_percent": util_pct,
            "status": status,
            "status_label": label,
            "badge_color": badge_color,
        }

    return {
        "group_id": group.id,
        "name": group.name,
        "slug": group.slug,
        "description": group.description,
        "icon": group.icon,
        "color": group.color,
        "currency": target_currency,
        "item_count": total_items_count,
        "items": items_breakdown,
        "best_split_total": round(total_best_split, 2),
        "total_msrp": round(total_msrp, 2),
        "total_savings": round(total_savings, 2),
        "total_savings_percent": total_savings_pct,
        "single_store_baskets": single_store_baskets,
        "budget_analysis": budget_info,
    }


def format_currency(amount: float, currency: str) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "CAD": "CA$", "AUD": "AU$", "JPY": "¥"}.get(currency, f"{currency} ")
    if amount < 0:
        return f"-{sym}{abs(amount):,.2f}"
    return f"{sym}{amount:,.2f}"


def generate_smart_group_suggestions(products: List[Product]) -> List[Dict[str, Any]]:
    """
    Analyzes catalog products and recommends logical groupings
    based on category, brand, and hardware compatibility.
    """
    suggestions = []
    
    # 1. Cluster by Category
    category_groups: Dict[str, List[Product]] = defaultdict(list)
    for p in products:
        category_groups[p.category or "General"].append(p)

    category_metadata = {
        "Computers": {"name": "PC Battle Station & Hardware", "icon": "💻", "color": "#10b981", "desc": "High-performance memory, processors, and computer components."},
        "Electronics": {"name": "Consumer Tech & Display Gear", "icon": "⚡", "color": "#38bdf8", "desc": "Displays, smartphones, tablets, and smart tech."},
        "Audio": {"name": "Hi-Fi Studio & Audio Rig", "icon": "🎧", "color": "#c084fc", "desc": "Noise-canceling headphones, earbuds, and acoustic gear."},
        "Footwear": {"name": "Performance Running & Footwear", "icon": "👟", "color": "#fbbf24", "desc": "Road running shoes, athletic sneakers, and sportswear."},
        "Apparel": {"name": "Active Apparel & Wardrobe", "icon": "👕", "color": "#f43f5e", "desc": "Sportswear, outerwear, and essential garments."},
        "Appliances": {"name": "Smart Home & Appliances", "icon": "🏠", "color": "#a1a1aa", "desc": "Smart living and connected home hardware."},
    }

    for cat, prods in category_groups.items():
        if len(prods) >= 1:
            meta = category_metadata.get(cat, {
                "name": f"{cat} Collection",
                "icon": "📦",
                "color": "#10b981",
                "desc": f"Curated collection of {cat.lower()} products."
            })
            suggestions.append({
                "id": f"suggest_cat_{cat.lower()}",
                "name": meta["name"],
                "icon": meta["icon"],
                "color": meta["color"],
                "description": meta["desc"],
                "product_ids": [p.id for p in prods],
                "product_count": len(prods),
                "sample_products": [
                    {"id": p.id, "title": p.title, "image_url": p.image_url} for p in prods[:4]
                ],
                "is_smart": True,
                "smart_filter": f"category:{cat}",
            })

    # 2. Cluster by Brand (if >= 2 products share a brand)
    brand_groups: Dict[str, List[Product]] = defaultdict(list)
    for p in products:
        if p.brand and len(p.brand.strip()) > 1:
            brand_groups[p.brand.strip()].append(p)

    for brand, prods in brand_groups.items():
        if len(prods) >= 2:
            suggestions.append({
                "id": f"suggest_brand_{brand.lower().replace(' ', '_')}",
                "name": f"{brand} Ecosystem Suite",
                "icon": "🏷️",
                "color": "#e4e4e7",
                "description": f"All tracked gear from {brand}.",
                "product_ids": [p.id for p in prods],
                "product_count": len(prods),
                "sample_products": [
                    {"id": p.id, "title": p.title, "image_url": p.image_url} for p in prods[:4]
                ],
                "is_smart": True,
                "smart_filter": f"brand:{brand}",
            })

    return suggestions


# ─────────────────────────────────────────────────────────────────────────────
# Multi-Store Cart & Shipping Optimizer
# ─────────────────────────────────────────────────────────────────────────────

STORE_SHIPPING_RULES = {
    "amazon.com": {"name": "Amazon", "free_threshold": 35.0, "shipping_fee": 5.99},
    "amazon.in": {"name": "Amazon India", "free_threshold": 499.0, "shipping_fee": 40.0},
    "walmart.com": {"name": "Walmart", "free_threshold": 35.0, "shipping_fee": 6.99},
    "target.com": {"name": "Target", "free_threshold": 35.0, "shipping_fee": 5.99},
    "bestbuy.com": {"name": "Best Buy", "free_threshold": 35.0, "shipping_fee": 5.49},
    "newegg.com": {"name": "Newegg", "free_threshold": 40.0, "shipping_fee": 4.99},
    "bhphotovideo.com": {"name": "B&H Photo Video", "free_threshold": 49.0, "shipping_fee": 5.99},
    "currys.co.uk": {"name": "Currys UK", "free_threshold": 40.0, "shipping_fee": 4.50},
    "default": {"name": "Standard Retailer", "free_threshold": 50.0, "shipping_fee": 5.99},
}


def get_store_shipping_rule(domain: str) -> Dict[str, Any]:
    clean = domain.lower().replace("www.", "").strip()
    for d, rule in STORE_SHIPPING_RULES.items():
        if d in clean:
            return rule
    return STORE_SHIPPING_RULES["default"]


def compute_threshold_aware_cart_split(
    items: List[Dict[str, Any]],
    target_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Given a list of items with their store options, computes the optimal
    purchase distribution factoring in retailer free-shipping minimum thresholds.
    """
    if not items:
        return {
            "total_landed_cost": 0.0,
            "total_items_cost": 0.0,
            "total_shipping_cost": 0.0,
            "total_savings_vs_naive": 0.0,
            "stores": [],
            "explanation": "No items provided for optimization."
        }

    # Step 1: Naive Assignment (Pick cheapest store per item)
    naive_assignment = []
    all_candidate_stores = set()

    for it in items:
        opts = it.get("store_options", [])
        if not opts:
            continue
        # sort by price
        sorted_opts = sorted(opts, key=lambda x: x["price"])
        cheapest = sorted_opts[0]
        naive_assignment.append({
            "item_id": it.get("item_id"),
            "title": it.get("title", "Product"),
            "quantity": it.get("quantity", 1),
            "chosen_store": cheapest["store_domain"],
            "store_name": cheapest.get("store_name", cheapest["store_domain"]),
            "price": cheapest["price"],
            "url": cheapest.get("url", ""),
            "all_options": opts
        })
        for opt in opts:
            all_candidate_stores.add(opt["store_domain"])

    def evaluate_cart_assignment(assignment):
        store_subtotals = defaultdict(float)
        store_items = defaultdict(list)

        for entry in assignment:
            s_domain = entry["chosen_store"]
            line_total = entry["price"] * entry["quantity"]
            store_subtotals[s_domain] += line_total
            store_items[s_domain].append(entry)

        total_items = 0.0
        total_shipping = 0.0
        store_reports = []

        for s_domain, subtotal in store_subtotals.items():
            rule = get_store_shipping_rule(s_domain)
            qualifies_free = subtotal >= rule["free_threshold"]
            fee = 0.0 if qualifies_free else rule["shipping_fee"]

            total_items += subtotal
            total_shipping += fee

            store_reports.append({
                "store_domain": s_domain,
                "store_name": store_items[s_domain][0]["store_name"],
                "subtotal": round(subtotal, 2),
                "free_threshold": rule["free_threshold"],
                "is_free_shipping": qualifies_free,
                "shipping_fee": round(fee, 2),
                "landed_cost": round(subtotal + fee, 2),
                "items_count": len(store_items[s_domain]),
                "items": [
                    {
                        "item_id": it["item_id"],
                        "title": it["title"],
                        "price": it["price"],
                        "quantity": it["quantity"],
                        "url": it["url"]
                    }
                    for it in store_items[s_domain]
                ]
            })

        landed_total = total_items + total_shipping
        return landed_total, total_items, total_shipping, store_reports

    naive_landed, naive_items_total, naive_ship, naive_stores = evaluate_cart_assignment(naive_assignment)

    # Step 2: Threshold Optimization
    # Greedily attempt to reassign items to stores paying shipping to clear free-shipping thresholds
    best_assignment = list(naive_assignment)
    best_landed = naive_landed
    best_items_total = naive_items_total
    best_ship = naive_ship
    best_stores = naive_stores
    strategy_used = "NAIVE_SPLIT"
    explanation = "Standard lowest-price split across stores."

    # Try shifting items to eliminate shipping fees
    improved = True
    iterations = 0
    while improved and iterations < 10:
        improved = False
        iterations += 1

        for idx, entry in enumerate(best_assignment):
            current_store = entry["chosen_store"]
            for opt in entry["all_options"]:
                target_store = opt["store_domain"]
                if target_store == current_store:
                    continue

                # Candidate assignment
                candidate_assign = [dict(a) for a in best_assignment]
                candidate_assign[idx]["chosen_store"] = target_store
                candidate_assign[idx]["store_name"] = opt.get("store_name", target_store)
                candidate_assign[idx]["price"] = opt["price"]
                candidate_assign[idx]["url"] = opt.get("url", "")

                c_landed, c_items, c_ship, c_stores = evaluate_cart_assignment(candidate_assign)

                if c_landed < best_landed - 0.01:
                    best_assignment = candidate_assign
                    best_landed = c_landed
                    best_items_total = c_items
                    best_ship = c_ship
                    best_stores = c_stores
                    improved = True
                    strategy_used = "THRESHOLD_OPTIMIZED"
                    explanation = f"Shifted '{entry['title'][:30]}' to {opt.get('store_name', target_store)} to clear shipping minimum, saving on delivery fees."
                    break
            if improved:
                break

    # Step 3: Check single-store baskets with 100% coverage
    for store_dom in all_candidate_stores:
        can_fulfill_all = True
        single_assign = []
        for entry in items:
            opts = entry.get("store_options", [])
            matching = next((o for o in opts if o["store_domain"] == store_dom), None)
            if not matching:
                can_fulfill_all = False
                break
            single_assign.append({
                "item_id": entry.get("item_id"),
                "title": entry.get("title", "Product"),
                "quantity": entry.get("quantity", 1),
                "chosen_store": store_dom,
                "store_name": matching.get("store_name", store_dom),
                "price": matching["price"],
                "url": matching.get("url", ""),
                "all_options": opts
            })

        if can_fulfill_all:
            s_landed, s_items, s_ship, s_stores = evaluate_cart_assignment(single_assign)
            if s_landed < best_landed - 0.01:
                best_assignment = single_assign
                best_landed = s_landed
                best_items_total = s_items
                best_ship = s_ship
                best_stores = s_stores
                strategy_used = "SINGLE_STORE_OPTIMIZED"
                explanation = f"Purchasing entire cart from {s_stores[0]['store_name']} is cheapest overall when factoring in consolidated shipping."

    total_savings = max(0.0, round(naive_landed - best_landed, 2))

    return {
        "strategy": strategy_used,
        "explanation": explanation,
        "target_currency": target_currency,
        "total_landed_cost": round(best_landed, 2),
        "total_items_cost": round(best_items_total, 2),
        "total_shipping_cost": round(best_ship, 2),
        "naive_split_cost": round(naive_landed, 2),
        "total_savings_vs_naive": total_savings,
        "stores_count": len(best_stores),
        "stores": best_stores
    }

