# Ported from Antigravity/pricehound/backend/app/services/spec_intelligence.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
import re
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone


def extract_spec_intelligence(
    product_title: str,
    price: float,
    currency: str = "USD",
    category: str = "",
    description: str = ""
) -> Dict[str, Any]:
    """
    Extracts hardware/product specifications from titles and descriptions,
    computes Unit Metric Costs ($/GB, $/100g, $/Watt, $/Hz), and evaluates
    Shrinkflation and silent hardware component downgrade risk.
    """
    full_text = f"{product_title} {description}".lower()
    metrics: List[Dict[str, Any]] = []

    # 1. Storage / RAM / VRAM Extraction
    storage_gb = None
    m_tb = re.search(r"(\d+(?:\.\d+)?)\s*(?:tb|terabyte)", full_text)
    if m_tb:
        storage_gb = float(m_tb.group(1)) * 1024
    else:
        m_gb = re.search(r"(\d+)\s*(?:gb|gigabyte)", full_text)
        if m_gb:
            storage_gb = float(m_gb.group(1))

    if storage_gb and storage_gb > 0 and price > 0:
        cost_per_gb = round(price / storage_gb, 3)
        metrics.append({
            "metric_name": "Storage / RAM Cost",
            "unit": "$ / GB",
            "value": f"{currency} {cost_per_gb:.3f} / GB",
            "raw_value": cost_per_gb,
            "benchmark_rating": "EXCELLENT" if cost_per_gb < 0.08 else ("AVERAGE" if cost_per_gb < 0.20 else "PREMIUM"),
            "spec_extracted": f"{int(storage_gb) if storage_gb < 1024 else f'{storage_gb/1024:.1f} TB'} Capacity"
        })

    # 2. VRAM Specific (GPUs)
    m_vram = re.search(r"(\d+)\s*gb\s*(?:gddr\d|vram|video\s+memory)", full_text)
    if m_vram and price > 0:
        vram_gb = float(m_vram.group(1))
        cost_per_vram = round(price / vram_gb, 2)
        metrics.append({
            "metric_name": "VRAM Density Cost",
            "unit": "$ / GB VRAM",
            "value": f"{currency} {cost_per_vram:.2f} / GB VRAM",
            "raw_value": cost_per_vram,
            "benchmark_rating": "GREAT_VALUE" if cost_per_vram < 40 else "STANDARD",
            "spec_extracted": f"{int(vram_gb)} GB GDDR Video Memory"
        })

    # 3. Refresh Rate / Display
    m_hz = re.search(r"(\d{2,3})\s*hz", full_text)
    if m_hz and price > 0:
        hz_val = int(m_hz.group(1))
        cost_per_hz = round(price / hz_val, 2)
        metrics.append({
            "metric_name": "Refresh Rate Cost",
            "unit": "$ / Hz",
            "value": f"{currency} {cost_per_hz:.2f} / Hz",
            "raw_value": cost_per_hz,
            "benchmark_rating": "HIGH_FPS_VALUE" if cost_per_hz < 2.0 else "STANDARD",
            "spec_extracted": f"{hz_val} Hz Display Refresh Rate"
        })

    # 4. Weight / Quantity (Shrinkflation check for groceries / consumables)
    m_weight = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|grams|kg|oz|lbs|ml|count|pk|pack)", full_text)
    weight_str = m_weight.group(0) if m_weight else None
    if weight_str:
        metrics.append({
            "metric_name": "Unit Package Size",
            "unit": "Size",
            "value": weight_str.upper(),
            "raw_value": 0.0,
            "benchmark_rating": "AUTHENTIC",
            "spec_extracted": f"Package Size: {weight_str}"
        })

    # 5. Component Downgrade & Shrinkflation Detection
    downgrade_flags = []
    if "qlc" in full_text and ("nvme" in full_text or "ssd" in full_text):
        downgrade_flags.append("QLC NAND detected (Lower write endurance vs TLC NAND).")
    if any(k in full_text for k in ["rev 2.0", "v2", "rev 3.0", "revision 2"]):
        downgrade_flags.append("Hardware Revision V2/Rev 2.0 (Check if thermal heatsink or VRMs were slimmed down).")
    if "refurbished" in full_text or "renewed" in full_text:
        downgrade_flags.append("Renewed / Refurbished unit (Verify battery health & warranty parity).")
    if "lite" in full_text or "se" in full_text:
        downgrade_flags.append("Lite/SE Edition (Features lower clock speeds or trimmed feature set).")

    shrinkflation_risk_score = 15 if len(downgrade_flags) == 0 else (45 if len(downgrade_flags) == 1 else 75)
    shrinkflation_risk_level = "LOW_RISK" if shrinkflation_risk_score <= 25 else ("MODERATE_RISK" if shrinkflation_risk_score <= 50 else "HIGH_RISK")

    spec_integrity_score = 100 - shrinkflation_risk_score

    return {
        "spec_integrity_score": spec_integrity_score,
        "shrinkflation_risk_level": shrinkflation_risk_level,
        "downgrade_flags": downgrade_flags,
        "is_spec_verified": len(downgrade_flags) == 0,
        "unit_metrics": metrics,
        "verdict": (
            "✨ Pure Spec Authenticity: No component downgrades or shrinkflation indicators detected."
            if len(downgrade_flags) == 0 else
            f"⚠️ Hardware Revision Alert: {downgrade_flags[0]}"
        ),
        "analyzed_at": datetime.now(timezone.utc).isoformat()
    }
