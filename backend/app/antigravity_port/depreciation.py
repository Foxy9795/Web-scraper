# Ported from Antigravity/pricehound/backend/app/services/depreciation.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
import re
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone


# Empirical Depreciation Decay Models (% of Original Price Retained)
CATEGORY_DEPRECIATION_CURVES: Dict[str, Dict[str, Any]] = {
    "apple": {
        "name": "Apple Ecosystem Premium Retention",
        "retention": {0: 1.0, 6: 0.88, 12: 0.78, 18: 0.68, 24: 0.60, 30: 0.52, 36: 0.45},
        "optimal_exit_month": 22,
        "exit_rationale": "Resell right before the 2-year cycle refresh to capture ~62% residual value."
    },
    "gpu": {
        "name": "GPU / Graphics Card Architecture Cycle",
        "retention": {0: 1.0, 6: 0.85, 12: 0.72, 18: 0.58, 24: 0.46, 30: 0.38, 36: 0.30},
        "optimal_exit_month": 18,
        "exit_rationale": "Resell 4-6 months before next-gen GPU architecture launch to avoid generational drop."
    },
    "laptop": {
        "name": "Windows PC Laptop Depreciation",
        "retention": {0: 1.0, 6: 0.80, 12: 0.65, 18: 0.52, 24: 0.42, 30: 0.34, 36: 0.28},
        "optimal_exit_month": 14,
        "exit_rationale": "Resell during back-to-school peak demand at month 12-14."
    },
    "camera": {
        "name": "Pro Camera & Optics Value Preservation",
        "retention": {0: 1.0, 6: 0.90, 12: 0.82, 18: 0.75, 24: 0.68, 30: 0.62, 36: 0.56},
        "optimal_exit_month": 24,
        "exit_rationale": "Camera bodies and glass hold value extremely well through 24 months."
    },
    "phone": {
        "name": "Smartphone Annual Refresh Curve",
        "retention": {0: 1.0, 6: 0.82, 12: 0.68, 18: 0.54, 24: 0.44, 30: 0.35, 36: 0.28},
        "optimal_exit_month": 11,
        "exit_rationale": "Trade in or sell 30 days before the annual flagship announcement."
    },
    "general": {
        "name": "Standard Consumer Electronics Curve",
        "retention": {0: 1.0, 6: 0.82, 12: 0.68, 18: 0.55, 24: 0.45, 30: 0.36, 36: 0.30},
        "optimal_exit_month": 18,
        "exit_rationale": "Resell around month 18 for optimal balance of usage duration and recovered cash."
    }
}


def calculate_tco_and_depreciation(
    product_title: str,
    brand: str,
    price: float,
    currency: str = "USD",
    category: str = ""
) -> Dict[str, Any]:
    """
    Computes Total Cost of Ownership (TCO), projected secondary market resale values,
    cost per month of ownership, and the optimal resale exit window.
    """
    if not price or price <= 0:
        raise ValueError("A real scraped price is required (no placeholder price is assumed).")

    title_lower = product_title.lower()
    brand_lower = (brand or "").lower()

    # Determine product curve
    if "apple" in brand_lower or "macbook" in title_lower or "ipad" in title_lower or "iphone" in title_lower:
        model_key = "apple"
    elif any(k in title_lower for k in ["rtx", "radeon", "geforce", "gpu", "graphics card"]):
        model_key = "gpu"
    elif any(k in title_lower for k in ["laptop", "notebook", "thinkpad", "zenbook", "spectre"]):
        model_key = "laptop"
    elif any(k in title_lower for k in ["camera", "dslr", "mirrorless", "lens", "sony a7", "nikon", "canon"]):
        model_key = "camera"
    elif any(k in title_lower for k in ["phone", "galaxy", "pixel", "oneplus", "smartphone"]):
        model_key = "phone"
    else:
        model_key = "general"

    curve_info = CATEGORY_DEPRECIATION_CURVES[model_key]
    retention_map = curve_info["retention"]

    timeline_points = []
    months_list = [0, 6, 12, 18, 24, 30, 36]

    for m in months_list:
        ret_rate = retention_map.get(m, 0.30)
        resale_val = round(price * ret_rate, 2)
        total_depreciated = round(price - resale_val, 2)
        cost_per_month = round(total_depreciated / m, 2) if m > 0 else 0.0

        timeline_points.append({
            "month": m,
            "label": f"Month {m}" if m > 0 else "Purchase (New)",
            "resale_value": resale_val,
            "retained_pct": round(ret_rate * 100.0, 1),
            "depreciated_amount": total_depreciated,
            "cost_per_month": cost_per_month,
            "currency": currency
        })

    # Summary metrics
    one_year_point = timeline_points[2]  # Month 12
    two_year_point = timeline_points[4]  # Month 24

    one_year_cost_pm = one_year_point["cost_per_month"]
    two_year_cost_pm = two_year_point["cost_per_month"]

    return {
        "is_estimate": True,
        "disclaimer": "Typical resale retention for this kind of product, not tracked resale prices. Real resale value varies with condition and demand.",
        "category_model": curve_info["name"],
        "purchase_price": price,
        "currency": currency,
        "optimal_exit_month": curve_info["optimal_exit_month"],
        "exit_recommendation": curve_info["exit_rationale"],
        "one_year_resale_value": one_year_point["resale_value"],
        "one_year_cost_per_month": one_year_cost_pm,
        "two_year_resale_value": two_year_point["resale_value"],
        "two_year_cost_per_month": two_year_cost_pm,
        "timeline": timeline_points,
        "calculated_at": datetime.now(timezone.utc).isoformat()
    }
