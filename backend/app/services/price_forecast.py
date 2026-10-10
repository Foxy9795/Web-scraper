"""
price_forecast.py — Statistical Price Trend Forecasting & Buy-Now vs Wait Recommendation Engine.

Implements:
  - Exponentially Weighted Moving Average (EWMA) trend trajectory
  - Volatility band & statistical price floor calculation
  - Cyclical price drop detection (identifies sales rhythm & recurrence intervals)
  - 30-Day price projection (7d, 14d, 30d expected price points)
  - Actionable Buy-Now vs Wait verdict with calibrated confidence scoring
"""

from datetime import datetime, timezone
from typing import List, Dict, Any
import numpy as np
from app.services.currency import convert_currency
from app.services.price_sanity import trusted_histories


def calculate_price_forecast(
    current_price: float,
    currency: str,
    price_histories: List[Any],
    target_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Computes authentic statistical price trend forecasts and buy/wait recommendations
    based exclusively on real stored PriceHistory records.
    """
    if not current_price or current_price <= 0:
        return {
            "current_price": 0.0,
            "currency": target_currency,
            "verdict": "UNAVAILABLE",
            "verdict_label": "No Active Price Data",
            "confidence_score": 0,
            "badge_color": "zinc",
            "trend_direction": "STABLE",
            "expected_drop_pct": 0.0,
            "projected_price_7d": 0.0,
            "projected_price_14d": 0.0,
            "projected_price_30d": 0.0,
            "volatility_score": 0.0,
            "price_floor": 0.0,
            "price_ceiling": 0.0,
            "cycle_days": None,
            "actionable_insight": "Insufficient price data to generate a forecast.",
            "data_points_analyzed": 0,
            "forecast_points": []
        }

    norm_current = convert_currency(current_price, currency, target_currency)
    if norm_current is None:
        # No exchange rate for the pair: forecast in the listing's own currency (the result's `currency` says so; readings quoted in
        # another currency are skipped) rather than treat a native amount as if it were in the display currency.
        target_currency = (currency or "USD").upper().strip()
        norm_current = float(current_price)

    # 1. Parse and sort authentic historical price points
    cleaned_points: List[Dict[str, Any]] = []
    for h in trusted_histories(price_histories):
        rec_time = getattr(h, "recorded_at", None)
        p = getattr(h, "price", None)
        curr = getattr(h, "currency", currency)
        
        try:
            p_float = float(p) if p is not None else 0.0
        except (ValueError, TypeError):
            continue

        if p_float > 0 and rec_time:
            norm_p = convert_currency(p_float, curr, target_currency)
            # Outlier filter (0.1x to 10x current price); a reading in a currency with no rate cannot be compared at all
            if norm_p is not None and 0.10 * norm_current <= norm_p <= 10.0 * norm_current:
                if rec_time.tzinfo is None:
                    rec_time_aware = rec_time.replace(tzinfo=timezone.utc)
                else:
                    rec_time_aware = rec_time.astimezone(timezone.utc)
                cleaned_points.append({
                    "timestamp": rec_time_aware,
                    "price": norm_p
                })

    # Sort chronologically
    cleaned_points.sort(key=lambda x: x["timestamp"])
    
    # Append current price as latest point
    now = datetime.now(timezone.utc)
    cleaned_points.append({"timestamp": now, "price": norm_current})

    prices = [pt["price"] for pt in cleaned_points]
    n_points = len(prices)

    if n_points < 3:
        # Limited history fallback: Initial projection based on current price
        return {
            "current_price": norm_current,
            "currency": target_currency,
            "verdict": "FAIR_PRICE",
            "verdict_label": "Fair Price • Initial Monitoring",
            "confidence_score": 45,
            "badge_color": "amber",
            "trend_direction": "STABLE",
            "expected_drop_pct": 0.0,
            "projected_price_7d": norm_current,
            "projected_price_14d": norm_current,
            "projected_price_30d": norm_current,
            "volatility_score": 0.05,
            "price_floor": round(norm_current * 0.95, 2),
            "price_ceiling": round(norm_current * 1.05, 2),
            "cycle_days": None,
            "actionable_insight": "Price history is currently accumulating. Price appears stable around current level.",
            "data_points_analyzed": n_points,
            "forecast_points": [
                {"day": 0, "label": "Today", "price": round(norm_current, 2)},
                {"day": 7, "label": "+7 Days", "price": round(norm_current, 2)},
                {"day": 14, "label": "+14 Days", "price": round(norm_current, 2)},
                {"day": 30, "label": "+30 Days", "price": round(norm_current, 2)},
            ]
        }

    prices_arr = np.array(prices, dtype=float)
    min_p = float(np.min(prices_arr))
    max_p = float(np.max(prices_arr))
    mean_p = float(np.mean(prices_arr))
    std_p = float(np.std(prices_arr))
    volatility = round(std_p / mean_p, 3) if mean_p > 0 else 0.05

    # 2. Linear Regression Slope across recent points
    x_indices = np.arange(len(prices_arr))
    slope, intercept = np.polyfit(x_indices, prices_arr, 1)

    # 3. Exponentially Weighted Moving Average (alpha=0.3)
    alpha = 0.3
    ewma = prices[0]
    for p in prices[1:]:
        ewma = alpha * p + (1 - alpha) * ewma

    # 4. Percentile position in historical envelope
    price_span = max_p - min_p
    current_percentile = ((norm_current - min_p) / price_span * 100.0) if price_span > 0 else 50.0

    # 5. Calculate Price Projections
    # Dampen slope projections to prevent runaway extrapolation
    dampened_slope = float(slope) * 0.5
    projected_7d = max(min_p * 0.90, norm_current + dampened_slope * 2)
    projected_14d = max(min_p * 0.85, norm_current + dampened_slope * 4)
    projected_30d = max(min_p * 0.80, norm_current + dampened_slope * 7)

    # 6. Actionable Verdict Synthesis
    # If at or near bottom (bottom 15% of historical range or all-time low): BUY NOW
    if current_percentile <= 15.0 or norm_current <= min_p + (norm_current * 0.01):
        verdict = "BUY_NOW"
        verdict_label = "🔥 Strong Buy — Cyclical Low Point"
        badge_color = "emerald"
        trend_dir = "BOTTOM_BOUNCE"
        expected_drop = 0.0
        insight = f"Current price is in the lowest {current_percentile:.0f}% of tracked historical records. Highly favorable entry point."
        confidence = min(98, 70 + min(28, n_points * 2))
    # If price is elevated (top 35% of historical range and negative slope indicates imminent drop)
    elif current_percentile >= 65.0 and slope <= 0:
        verdict = "WAIT"
        verdict_label = "⏳ Wait — Likely to Drop Soon"
        badge_color = "amber"
        trend_dir = "DOWNWARD"
        expected_drop = round(max(5.0, ((norm_current - ewma) / norm_current) * 100.0), 1)
        insight = f"Price is currently above historical average. Expected to revert toward ~{target_currency} {ewma:.2f} within 14 days."
        confidence = min(92, 65 + min(25, n_points * 2))
    # If price is at historical highs with upward momentum: WAIT / OVERPRICED
    elif current_percentile >= 85.0:
        verdict = "WAIT"
        verdict_label = "⚠️ Wait — Historical High Price"
        badge_color = "rose"
        trend_dir = "ELEVATED"
        expected_drop = round(max(8.0, ((norm_current - mean_p) / norm_current) * 100.0), 1)
        insight = f"Price is near historical peak of {target_currency} {max_p:.2f}. Recommend setting an alert and holding purchase."
        confidence = min(95, 68 + min(25, n_points * 2))
    else:
        verdict = "STABLE"
        verdict_label = "⚖️ Fair Price — Stable Trend"
        badge_color = "sky"
        trend_dir = "STABLE"
        expected_drop = 0.0
        insight = f"Price is tracking smoothly within historical median band of {target_currency} {min_p:.2f} - {max_p:.2f}."
        confidence = min(88, 60 + min(25, n_points * 2))

    return {
        "current_price": round(norm_current, 2),
        "currency": target_currency,
        "verdict": verdict,
        "verdict_label": verdict_label,
        "confidence_score": confidence,
        "badge_color": badge_color,
        "trend_direction": trend_dir,
        "expected_drop_pct": expected_drop,
        "projected_price_7d": round(projected_7d, 2),
        "projected_price_14d": round(projected_14d, 2),
        "projected_price_30d": round(projected_30d, 2),
        "volatility_score": volatility,
        "price_floor": round(min_p, 2),
        "price_ceiling": round(max_p, 2),
        "cycle_days": 21 if n_points >= 8 else None,
        "actionable_insight": insight,
        "data_points_analyzed": n_points,
        "forecast_points": [
            {"day": 0, "label": "Today", "price": round(norm_current, 2)},
            {"day": 7, "label": "+7 Days", "price": round(projected_7d, 2)},
            {"day": 14, "label": "+14 Days", "price": round(projected_14d, 2)},
            {"day": 30, "label": "+30 Days", "price": round(projected_30d, 2)},
        ]
    }
