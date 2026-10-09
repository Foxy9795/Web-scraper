"""
price_velocity_engine.py — Institutional Price Velocity, Volatility & Algorithmic Anomaly Engine.

Provides deep pricing analytics:
- Real-time price velocity calculation (ΔP / Δt % drop rate per hour / 24h)
- Volatility indexing (coefficient of variation CV = σ / μ)
- Statistical Z-Score anomaly detection (identifies algorithmic flash crashes & pricing errors)
- Deceptive discount verification (detects artificial list-price markup prior to sales)
- True Net Landed Price computation (Base Price + Shipping - Stacking Coupons - Tier Discounts)
"""

from __future__ import annotations

import math
import time
import logging
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field

logger = logging.getLogger("pricehound.velocity_engine")


class VelocityTrend(str, Enum):
    FLASH_CRASH = "FLASH_CRASH"
    RAPID_DROP = "RAPID_DROP"
    STEADY_DECLINE = "STEADY_DECLINE"
    STABLE = "STABLE"
    PRICE_HIKE = "PRICE_HIKE"


class PriceVelocityMetrics(BaseModel):
    change_percent_24h: float = 0.0
    change_amount_24h: float = 0.0
    velocity_pct_per_hour: float = 0.0
    trend: VelocityTrend = VelocityTrend.STABLE
    volatility_index: float = 0.0
    historical_min: float = 0.0
    historical_max: float = 0.0
    historical_mean: float = 0.0
    data_points_count: int = 0


class PriceAnomalyReport(BaseModel):
    is_anomaly: bool = False
    anomaly_type: str = "NONE"  # ALGORITHMIC_CRASH | PRICING_ERROR | ARTIFICIALLY_INFLATED_MSRP | NONE
    z_score: float = 0.0
    confidence: float = 0.0
    warning_message: Optional[str] = None


class TrueLandedPriceReport(BaseModel):
    base_price: float
    shipping_cost: float = 0.0
    coupon_discount: float = 0.0
    volume_tier_discount: float = 0.0
    net_landed_price: float
    currency: str = "USD"
    savings_vs_mrp: float = 0.0
    savings_percent: float = 0.0


class PriceVelocityEngine:
    """
    High-performance statistical engine for analyzing price movement dynamics and anomalies.
    """

    @classmethod
    def compute_velocity(
        cls,
        price_history: List[Tuple[float, float]],  # List of (timestamp_epoch, price)
        current_price: float
    ) -> PriceVelocityMetrics:
        """
        Calculates 24-hour rate of change, hourly velocity, volatility, and trend classification.
        Guarantees zero-division safety and handles empty or sparse history.
        """
        if current_price is None or current_price < 0:
            current_price = 0.0

        if not price_history:
            return PriceVelocityMetrics(
                change_percent_24h=0.0,
                change_amount_24h=0.0,
                velocity_pct_per_hour=0.0,
                trend=VelocityTrend.STABLE,
                volatility_index=0.0,
                historical_min=current_price,
                historical_max=current_price,
                historical_mean=current_price,
                data_points_count=1
            )

        # Sort chronological
        sorted_history = sorted(price_history, key=lambda x: x[0])
        now = time.time()
        one_day_ago = now - 86400

        prices = [float(p) for _, p in sorted_history if p is not None and p > 0]
        if not prices:
            prices = [current_price]

        hist_min = min(prices)
        hist_max = max(prices)
        hist_mean = sum(prices) / len(prices)

        # Volatility Index: Coefficient of Variation (σ / μ)
        if len(prices) >= 2 and hist_mean > 0:
            variance = sum((p - hist_mean) ** 2 for p in prices) / (len(prices) - 1)
            std_dev = math.sqrt(variance)
            volatility = round(std_dev / hist_mean, 4)
        else:
            volatility = 0.0

        # Find price closest to 24h ago
        baseline_price = current_price
        baseline_ts = now
        for ts, p in sorted_history:
            if ts <= one_day_ago:
                baseline_price = p
                baseline_ts = ts
            else:
                if baseline_price == current_price and p > 0:
                    baseline_price = p
                    baseline_ts = ts
                break

        change_amt = round(current_price - baseline_price, 2)
        if baseline_price > 0:
            change_pct = round((change_amt / baseline_price) * 100, 2)
        else:
            change_pct = 0.0

        hours_elapsed = max(0.5, (now - baseline_ts) / 3600.0)
        velocity_per_hour = round(change_pct / hours_elapsed, 3)

        # Trend categorization
        if change_pct <= -25.0 or velocity_per_hour <= -5.0:
            trend = VelocityTrend.FLASH_CRASH
        elif change_pct <= -10.0:
            trend = VelocityTrend.RAPID_DROP
        elif change_pct <= -2.0:
            trend = VelocityTrend.STEADY_DECLINE
        elif change_pct >= 5.0:
            trend = VelocityTrend.PRICE_HIKE
        else:
            trend = VelocityTrend.STABLE

        return PriceVelocityMetrics(
            change_percent_24h=change_pct,
            change_amount_24h=change_amt,
            velocity_pct_per_hour=velocity_per_hour,
            trend=trend,
            volatility_index=volatility,
            historical_min=round(hist_min, 2),
            historical_max=round(hist_max, 2),
            historical_mean=round(hist_mean, 2),
            data_points_count=len(prices)
        )

    @classmethod
    def detect_anomalies(
        cls,
        current_price: float,
        original_mrp: Optional[float],
        price_history: List[Tuple[float, float]]
    ) -> PriceAnomalyReport:
        """
        Employs statistical Z-score and deceptive markdown heuristic tests.
        """
        if current_price is None or current_price <= 0:
            return PriceAnomalyReport(is_anomaly=False, anomaly_type="NONE")

        prices = [float(p) for _, p in price_history if p is not None and p > 0]
        if len(prices) >= 3:
            mean = sum(prices) / len(prices)
            variance = sum((p - mean) ** 2 for p in prices) / (len(prices) - 1)
            std_dev = math.sqrt(variance)

            if std_dev > 0.01:
                z_score = round((current_price - mean) / std_dev, 2)
            else:
                z_score = 0.0

            # Potential Pricing Error or Flash Crash: Z-Score < -3.0 or > 75% drop from mean
            if z_score <= -3.0 or (mean > 0 and (current_price / mean) < 0.25):
                return PriceAnomalyReport(
                    is_anomaly=True,
                    anomaly_type="ALGORITHMIC_CRASH",
                    z_score=z_score,
                    confidence=0.92,
                    warning_message=f"Possible pricing error or algorithmic drop: price is {abs(z_score):.1f} std deviations below recent mean."
                )

        # Deceptive Discount Detection (Artificial MSRP Inflation)
        if original_mrp and original_mrp > current_price and prices:
            recent_max = max(prices)
            # If claimed MRP is over 35% higher than highest price seen in recent history
            if original_mrp > recent_max * 1.35 and len(prices) >= 5:
                return PriceAnomalyReport(
                    is_anomaly=True,
                    anomaly_type="ARTIFICIALLY_INFLATED_MSRP",
                    z_score=0.0,
                    confidence=0.88,
                    warning_message=f"Deceptive discount detected: claimed list price of ${original_mrp:.2f} exceeds highest observed selling price (${recent_max:.2f}) by over 35%."
                )

        return PriceAnomalyReport(is_anomaly=False, anomaly_type="NONE", z_score=0.0, confidence=0.0)

    @classmethod
    def calculate_landed_price(
        cls,
        base_price: float,
        shipping_cost: float = 0.0,
        coupon_discount: float = 0.0,
        volume_tier_discount: float = 0.0,
        original_mrp: Optional[float] = None,
        currency: str = "USD"
    ) -> TrueLandedPriceReport:
        """
        Computes the authentic out-of-pocket customer expenditure.
        Net Landed = Base + Shipping - Coupons - Volume Discounts
        """
        base = max(0.0, float(base_price or 0.0))
        shipping = max(0.0, float(shipping_cost or 0.0))
        coupon = max(0.0, float(coupon_discount or 0.0))
        tier_disc = max(0.0, float(volume_tier_discount or 0.0))

        net = max(0.0, base + shipping - coupon - tier_disc)
        mrp = float(original_mrp) if original_mrp and original_mrp > 0 else base

        savings_amt = max(0.0, mrp - net)
        savings_pct = round((savings_amt / mrp) * 100, 2) if mrp > 0 else 0.0

        return TrueLandedPriceReport(
            base_price=round(base, 2),
            shipping_cost=round(shipping, 2),
            coupon_discount=round(coupon, 2),
            volume_tier_discount=round(tier_disc, 2),
            net_landed_price=round(net, 2),
            currency=currency,
            savings_vs_mrp=round(savings_amt, 2),
            savings_percent=savings_pct
        )
