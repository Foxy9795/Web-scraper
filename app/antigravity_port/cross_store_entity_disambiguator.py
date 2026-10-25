# Ported from Antigravity/pricehound/backend/app/scraper/cross_store_entity_disambiguator.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
cross_store_entity_disambiguator.py — Institutional Cross-Store Product Identity & Variant Disambiguator.

Solves the core challenge of cross-retailer arbitrage:
- Normalizes noisy, store-specific marketing titles (Amazon, Walmart, Best Buy, Target, B&H)
- Extracts Canonical Brand, Model Identifier, Condition Tier (New, Refurbished, Open-Box, Used)
- Isolates storage, memory, color, and packaging bundle modifiers (+ case, 2-pack)
- Computes deterministic Canonical SKU Fingerprint hashes
- Calculates pairwise equivalence confidence scores to prevent mismatched comparisons (e.g. New vs Refurbished)
"""

from __future__ import annotations

import re
import hashlib
import logging
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field

logger = logging.getLogger("pricehound.disambiguator")


class ConditionTier(str, Enum):
    NEW = "NEW"
    REFURBISHED = "REFURBISHED"
    OPEN_BOX = "OPEN_BOX"
    USED = "USED"


class DisambiguatedEntity(BaseModel):
    raw_title: str
    brand: Optional[str] = None
    canonical_model: Optional[str] = None
    condition: ConditionTier = ConditionTier.NEW
    storage_capacity: Optional[str] = None
    ram_capacity: Optional[str] = None
    color: Optional[str] = None
    is_bundle: bool = False
    bundle_components: List[str] = Field(default_factory=list)
    canonical_sku_hash: str = ""
    confidence: float = 1.0


class ProductEquivalenceReport(BaseModel):
    is_equivalent: bool
    similarity_score: float
    brand_match: bool
    model_match: bool
    condition_match: bool
    spec_match: bool
    bundle_match: bool
    mismatch_reasons: List[str] = Field(default_factory=list)


# Authoritative Brand Dictionary for high-accuracy normalization
KNOWN_BRANDS: Dict[str, List[str]] = {
    "apple": ["apple", "iphone", "ipad", "macbook", "airpods", "apple watch"],
    "samsung": ["samsung", "galaxy"],
    "sony": ["sony", "playstation", "bravia"],
    "microsoft": ["microsoft", "xbox", "surface"],
    "nintendo": ["nintendo", "switch"],
    "google": ["google", "pixel"],
    "dell": ["dell", "alienware"],
    "hp": ["hp", "hewlett packard", "omen", "victus"],
    "lenovo": ["lenovo", "thinkpad", "legion", "ideapad"],
    "asus": ["asus", "rog", "tuf"],
    "acer": ["acer", "predator", "nitro"],
    "lg": ["lg", "ultrafine", "oled"],
    "bose": ["bose", "quietcomfort"],
    "nike": ["nike", "air jordan", "jordan"],
    "adidas": ["adidas", "ultraboost"],
    "canon": ["canon", "eos"],
    "nikon": ["nikon", "coolpix"],
    "dyson": ["dyson", "v8", "v10", "v11", "v12", "v15"],
    "logitech": ["logitech", "logi"],
    "corsair": ["corsair"],
    "razer": ["razer"],
    "seagate": ["seagate"],
    "western digital": ["western digital", "wd", "sandisk"],
    "anker": ["anker", "soundcore", "eufy"],
    "garmin": ["garmin", "forerunner", "fenix"],
    "gopro": ["gopro", "hero"],
}

# Standardized Color Dictionary
STANDARD_COLORS = [
    "space black", "space gray", "natural titanium", "blue titanium",
    "white titanium", "black titanium", "midnight", "starlight",
    "phantom black", "titanium gray", "deep purple", "sierra blue",
    "rose gold", "graphite", "silver", "gold", "black", "white",
    "red", "blue", "green", "yellow", "purple", "pink", "orange",
    "grey", "gray", "charcoal", "obsidian", "hazel", "porcelain"
]

REFURBISHED_KEYWORDS = [
    "refurbished", "renewed", "restored", "reconditioned", "recertified",
    "grade a", "grade b", "seller refurbished", "factory refurbished"
]

OPEN_BOX_KEYWORDS = [
    "open box", "open-box", "floor model", "display model"
]

USED_KEYWORDS = [
    "pre-owned", "preowned", "used", "second hand", "secondhand"
]

BUNDLE_INDICATORS = [
    r"\+\s*[a-zA-Z0-9\s]+(?:case|cover|charger|adapter|kit|bundle|stand|bag|headset|warranty|card)",
    r"\b(?:bundle|combo|kit|with\s+(?:extra|bonus|free))\b",
    r"\b\d+\s*[-]?\s*pack\b",
    r"\btwin\s+pack\b"
]


class CrossStoreEntityDisambiguator:
    """
    Institutional engine that strips store noise, normalizes hardware specs,
    and assigns canonical identities across heterogeneous e-commerce platforms.
    """

    @classmethod
    def extract_brand(cls, text: str) -> Optional[str]:
        lower = text.lower()
        for brand, aliases in KNOWN_BRANDS.items():
            for alias in aliases:
                # Word boundary check to prevent substring false-positives
                if re.search(r'\b' + re.escape(alias) + r'\b', lower):
                    return brand
        return None

    @classmethod
    def extract_condition(cls, text: str) -> ConditionTier:
        lower = text.lower()
        for kw in REFURBISHED_KEYWORDS:
            if re.search(r'\b' + re.escape(kw) + r'\b', lower):
                return ConditionTier.REFURBISHED
        for kw in OPEN_BOX_KEYWORDS:
            if re.search(r'\b' + re.escape(kw) + r'\b', lower):
                return ConditionTier.OPEN_BOX
        for kw in USED_KEYWORDS:
            if re.search(r'\b' + re.escape(kw) + r'\b', lower):
                return ConditionTier.USED
        return ConditionTier.NEW

    @classmethod
    def extract_storage_and_ram(cls, text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Differentiates between onboard storage (ROM) and operating memory (RAM).
        e.g., '16GB RAM 512GB SSD' -> RAM: 16GB, Storage: 512GB
        """
        ram = None
        storage = None

        # Look specifically for RAM markers
        ram_match = re.search(r'\b(\d+\s*(?:GB|MB))\s*(?:RAM|Memory|Unified\s+Memory)\b', text, re.IGNORECASE)
        if ram_match:
            ram = ram_match.group(1).replace(" ", "").upper()

        # Look specifically for Storage / SSD markers
        ssd_match = re.search(r'\b(\d+\s*(?:GB|TB))\s*(?:SSD|Storage|ROM|NVMe|Hard\s+Drive)\b', text, re.IGNORECASE)
        if ssd_match:
            storage = ssd_match.group(1).replace(" ", "").upper()

        # Fallback general capacity markers
        all_capacities = re.findall(r'\b(\d+\s*(?:GB|TB))\b', text, re.IGNORECASE)
        for cap in all_capacities:
            norm_cap = cap.replace(" ", "").upper()
            if ram and norm_cap == ram:
                continue
            if not storage:
                storage = norm_cap

        return storage, ram

    @classmethod
    def extract_color(cls, text: str) -> Optional[str]:
        lower = text.lower()
        for c in STANDARD_COLORS:
            if re.search(r'\b' + re.escape(c) + r'\b', lower):
                return c.title()
        return None

    @classmethod
    def extract_bundle_modifiers(cls, text: str) -> Tuple[bool, List[str]]:
        components = []
        is_bundle = False
        lower = text.lower()
        for pattern in BUNDLE_INDICATORS:
            matches = re.findall(pattern, lower, re.IGNORECASE)
            if matches:
                is_bundle = True
                for m in matches:
                    components.append(m.strip())
        return is_bundle, list(set(components))

    @classmethod
    def clean_model_tokens(cls, text: str, brand: Optional[str]) -> str:
        """
        Strips store filler words, brand prefixes, marketing noise, and condition tags
        to expose the pure model core.
        """
        cleaned = text.lower()
        
        # Remove known store prefixes
        cleaned = re.sub(r'^(?:buy|new|official|genuine|authentic|refurbished|renewed)\s+', '', cleaned, flags=re.I)
        
        # Remove brand name if present at the start
        if brand and cleaned.startswith(brand):
            cleaned = cleaned[len(brand):].strip()
            
        # Strip condition keywords
        for kw in REFURBISHED_KEYWORDS + OPEN_BOX_KEYWORDS + USED_KEYWORDS:
            cleaned = re.sub(r'\b' + re.escape(kw) + r'\b', '', cleaned, flags=re.I)

        # Strip bundle indicators
        for pattern in BUNDLE_INDICATORS:
            cleaned = re.sub(pattern, '', cleaned, flags=re.I)

        # Strip generic product category and marketing descriptors
        cleaned = re.sub(
            r'\b(headphones|earphones|earbuds|headset|speaker|speakers|television|tv|monitor|laptop|notebook|phone|smartphone|console|controller|tablet|camera|vacuum|smartwatch|watch|over-the-ear|over-ear|on-ear|in-ear|noise-canceling|noise-cancelling|noise|canceling|cancelling|anc)\b',
            '', cleaned, flags=re.I
        )

        # Strip standard filler words
        cleaned = re.sub(r'\b(unlocked|factory|verizon|at&t|t-mobile|sprint|case|edition|wireless|bluetooth|wifi|5g|lte)\b', '', cleaned, flags=re.I)
        # Normalize punctuation and extra spaces
        cleaned = re.sub(r'[\(\)\[\]\{\}\-\–\—\:\,\+]', ' ', cleaned)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned

    @classmethod
    def compute_canonical_sku_hash(cls, entity: DisambiguatedEntity) -> str:
        """
        Produces a 16-character deterministic SHA-256 fingerprint for canonical cross-store grouping.
        """
        tokens = [
            entity.brand or "generic",
            (entity.canonical_model or "").lower().replace(" ", "")[:40],
            entity.storage_capacity or "none",
            entity.ram_capacity or "none",
            entity.condition.value,
            "bundle" if entity.is_bundle else "standalone"
        ]
        raw_key = "::".join(tokens)
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def disambiguate(
        cls,
        title: str,
        description: Optional[str] = None,
        specs: Optional[Dict[str, str]] = None
    ) -> DisambiguatedEntity:
        """
        Transforms raw store metadata into a clean DisambiguatedEntity.
        """
        text = title or ""
        brand = cls.extract_brand(text)
        condition = cls.extract_condition(text)
        storage, ram = cls.extract_storage_and_ram(text)
        color = cls.extract_color(text)
        is_bundle, bundle_items = cls.extract_bundle_modifiers(text)

        # Incorporate spec dictionaries if provided
        if specs:
            if not brand and "brand" in specs:
                brand = cls.extract_brand(specs["brand"]) or specs["brand"].lower().strip()
            if not storage and "storage" in specs:
                storage, _ = cls.extract_storage_and_ram(specs["storage"])
            if not ram and "ram" in specs:
                _, ram = cls.extract_storage_and_ram(specs["ram"])
            if not color and "color" in specs:
                color = specs["color"].strip()

        cleaned_model = cls.clean_model_tokens(text, brand)

        entity = DisambiguatedEntity(
            raw_title=title,
            brand=brand,
            canonical_model=cleaned_model,
            condition=condition,
            storage_capacity=storage,
            ram_capacity=ram,
            color=color,
            is_bundle=is_bundle,
            bundle_components=bundle_items
        )
        entity.canonical_sku_hash = cls.compute_canonical_sku_hash(entity)
        return entity

    @classmethod
    def compare_entities(
        cls,
        a: DisambiguatedEntity,
        b: DisambiguatedEntity
    ) -> ProductEquivalenceReport:
        """
        Rigorously evaluates whether two listings from different stores represent the exact same SKU.
        Returns pairwise equivalence, matching flags, and detailed mismatch reasons.
        """
        mismatches: List[str] = []

        brand_match = (a.brand == b.brand) if (a.brand and b.brand) else True
        if a.brand and b.brand and a.brand != b.brand:
            mismatches.append(f"BRAND_MISMATCH: '{a.brand}' vs '{b.brand}'")

        condition_match = (a.condition == b.condition)
        if not condition_match:
            mismatches.append(f"CONDITION_MISMATCH: Comparing {a.condition.value} with {b.condition.value}")

        spec_match = True
        if a.storage_capacity and b.storage_capacity and a.storage_capacity != b.storage_capacity:
            spec_match = False
            mismatches.append(f"STORAGE_MISMATCH: {a.storage_capacity} vs {b.storage_capacity}")

        if a.ram_capacity and b.ram_capacity and a.ram_capacity != b.ram_capacity:
            spec_match = False
            mismatches.append(f"RAM_MISMATCH: {a.ram_capacity} vs {b.ram_capacity}")

        bundle_match = (a.is_bundle == b.is_bundle)
        if not bundle_match:
            mismatches.append(f"BUNDLE_MISMATCH: Standalone vs Bundle ({a.is_bundle} vs {b.is_bundle})")

        # Extract alphanumeric hardware codes (e.g. WH-1000XM5, S24, RTX 4090, A2848)
        hw_pattern = r'\b[a-zA-Z0-9]+-[a-zA-Z0-9]+\b|\b[a-zA-Z]{1,4}\d{2,5}[a-zA-Z0-9]*\b'
        hw_a = set(re.findall(hw_pattern, a.raw_title.lower()))
        hw_b = set(re.findall(hw_pattern, b.raw_title.lower()))
        has_common_hw_code = bool(hw_a and hw_b and hw_a.intersection(hw_b))

        # Lexical model token overlap using rapidfuzz or set intersection
        from app.scraper.dedup import calculate_token_similarity
        model_sim = calculate_token_similarity(a.canonical_model or "", b.canonical_model or "")
        model_match = has_common_hw_code or (model_sim >= 0.55)
        if not model_match:
            mismatches.append(f"MODEL_DIVERGENCE: Similarity {model_sim:.2f} < 0.55")

        effective_model_score = max(model_sim, 0.95 if has_common_hw_code else 0.0)

        # Total similarity score
        weights = [
            (brand_match, 0.25),
            (effective_model_score >= 0.55, 0.35),
            (condition_match, 0.20),
            (spec_match, 0.15),
            (bundle_match, 0.05),
        ]
        score = round(sum(w for m, w in weights if m), 2)
        is_equiv = (score >= 0.75 and condition_match and spec_match)

        return ProductEquivalenceReport(
            is_equivalent=is_equiv,
            similarity_score=score,
            brand_match=brand_match,
            model_match=model_match,
            condition_match=condition_match,
            spec_match=spec_match,
            bundle_match=bundle_match,
            mismatch_reasons=mismatches
        )
