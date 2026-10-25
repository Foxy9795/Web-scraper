"""
spec_matcher.py — Category & Hardware Spec Matching Engine for PriceHound.

Evaluates standing category deal radars (e.g., "16GB RAM, RTX 4060, under $900")
against product listings by tokenizing and parsing technical specifications.
"""

import re
from typing import Dict, Any, Tuple
from app.services.currency import convert_currency


def extract_specs_from_text(title: str, description: str = "") -> Dict[str, Any]:
    """Extracts structured hardware specifications from raw text."""
    full_text = f"{title} {description}".lower()
    specs = {
        "ram_gb": None,
        "storage_gb": None,
        "gpu": None,
        "vram_gb": None,
        "refresh_rate_hz": None,
        "cpu": None,
    }

    # RAM: e.g. "16GB RAM", "32GB DDR5", "16 GB Memory", "64GB Unified Memory"
    m_ram = re.search(r"(\d+)\s*(?:gb|gigabyte)?\s*(?:ddr\d?|ram|memory|unified\s+memory)", full_text)
    if m_ram:
        try:
            specs["ram_gb"] = int(m_ram.group(1))
        except (ValueError, IndexError):
            pass

    # Storage: e.g. "1TB SSD", "512GB NVMe", "2TB PCIe"
    m_tb = re.search(r"(\d+(?:\.\d+)?)\s*(?:tb|terabyte)\s*(?:ssd|nvme|pcie|storage|hdd|drive)?", full_text)
    if m_tb:
        specs["storage_gb"] = int(float(m_tb.group(1)) * 1024)
    else:
        m_gb = re.search(r"(\d+)\s*(?:gb|gigabyte)\s*(?:ssd|nvme|pcie|storage|hdd|drive)", full_text)
        if m_gb:
            specs["storage_gb"] = int(m_gb.group(1))

    # GPU: e.g. "RTX 4060", "RTX 4070 Ti", "RX 7800 XT", "Radeon RX 6600"
    m_gpu = re.search(r"\b(rtx\s*\d{4}(?:\s*ti|\s*super)?|gtx\s*\d{4}|rx\s*\d{4}(?:\s*xt)?|geforce\s+rtx\s*\d{4})\b", full_text)
    if m_gpu:
        specs["gpu"] = m_gpu.group(1).upper()

    # VRAM: e.g. "8GB VRAM", "16GB GDDR6"
    m_vram = re.search(r"(\d+)\s*gb\s*(?:gddr\d|vram)", full_text)
    if m_vram:
        specs["vram_gb"] = int(m_vram.group(1))

    # Refresh rate: e.g. "144Hz", "165 Hz", "240Hz"
    m_hz = re.search(r"(\d{2,3})\s*hz", full_text)
    if m_hz:
        specs["refresh_rate_hz"] = int(m_hz.group(1))

    # CPU: e.g. "i7-13700H", "i9-14900K", "Ryzen 7 7840HS", "M3 Pro", "M2 Max"
    m_cpu = re.search(r"\b(i[3579]-?\d{4,5}[a-z]*|ryzen\s*[3579]\s*\d{4}[a-z]*|apple\s+m[1234]\s*(?:pro|max)?|m[1234]\s*(?:pro|max)?)\b", full_text)
    if m_cpu:
        specs["cpu"] = m_cpu.group(1).title()

    return specs


def evaluate_spec_criteria(
    criteria: Dict[str, Any],
    title: str,
    description: str = "",
    price: float = 0.0,
    currency: str = "USD",
    target_price: float = 0.0,
    target_currency: str = "USD"
) -> Tuple[bool, Dict[str, Any]]:
    """
    Evaluates whether a listing matches a user's SpecAlert criteria.
    Criteria can include:
      - min_ram_gb (int)
      - min_storage_gb (int)
      - gpu_contains (str, e.g. "4060")
      - keywords (list of str or str)
      - min_refresh_rate_hz (int)
      - cpu_contains (str)
    """
    reasons = []
    extracted = extract_specs_from_text(title, description)
    full_text = f"{title} {description}".lower()

    # 1. Price ceiling check with currency conversion
    norm_price = convert_currency(price, currency, target_currency)
    if target_price > 0 and norm_price is None:
        # Unknown is not a match: with no exchange rate the price cannot be checked against the ceiling.
        reasons.append(f"Price {price:.2f} {currency} cannot be compared with the {target_currency} target: no exchange rate")
        return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}
    if target_price > 0 and norm_price > target_price:
        reasons.append(f"Price {target_currency} {norm_price:.2f} exceeds target {target_currency} {target_price:.2f}")
        return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}

    # 2. Keywords check
    keywords = criteria.get("keywords")
    if keywords:
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        for kw in keywords:
            if kw.lower() not in full_text:
                reasons.append(f"Keyword '{kw}' not found in title/description")
                return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}

    # 3. RAM check
    min_ram = criteria.get("min_ram_gb")
    if min_ram is not None:
        try:
            min_ram = int(min_ram)
            if not extracted["ram_gb"] or extracted["ram_gb"] < min_ram:
                # Fallback check if string "16gb" or "32gb" is in text
                if f"{min_ram}gb" not in full_text and f"{min_ram} gb" not in full_text:
                    reasons.append(f"RAM ({extracted['ram_gb']}GB) is less than required {min_ram}GB")
                    return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}
        except (ValueError, TypeError):
            pass

    # 4. Storage check
    min_storage = criteria.get("min_storage_gb")
    if min_storage is not None:
        try:
            min_storage = int(min_storage)
            if not extracted["storage_gb"] or extracted["storage_gb"] < min_storage:
                reasons.append(f"Storage ({extracted['storage_gb']}GB) is less than required {min_storage}GB")
                return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}
        except (ValueError, TypeError):
            pass

    # 5. GPU check
    gpu_contains = criteria.get("gpu_contains")
    if gpu_contains:
        gpu_q = str(gpu_contains).lower().replace(" ", "")
        text_collapsed = full_text.replace(" ", "")
        if gpu_q not in text_collapsed:
            reasons.append(f"GPU query '{gpu_contains}' not found in listing")
            return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}

    # 6. Refresh rate check
    min_hz = criteria.get("min_refresh_rate_hz")
    if min_hz is not None:
        try:
            min_hz = int(min_hz)
            if not extracted["refresh_rate_hz"] or extracted["refresh_rate_hz"] < min_hz:
                reasons.append(f"Refresh rate ({extracted['refresh_rate_hz']}Hz) is less than required {min_hz}Hz")
                return False, {"matched": False, "reasons": reasons, "extracted_specs": extracted}
        except (ValueError, TypeError):
            pass

    return True, {
        "matched": True,
        "reasons": [],
        "normalized_price": norm_price,
        "currency": target_currency,
        "extracted_specs": extracted
    }
