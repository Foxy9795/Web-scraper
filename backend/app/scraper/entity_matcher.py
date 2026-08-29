"""
PriceHound Gen 5 — Hardened Entity Matcher & Invariant Validation Engine.
Zero-Tolerance Rule: Never match accessories with hardware, never match conflicting
models (Series X vs Series S, PS5 vs PS4, 3060 vs 3050, 12GB vs 8GB), and correctly
resolve brand-ecosystem relationships (Microsoft <-> Xbox, Sony <-> PlayStation).
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple, Set

logger = logging.getLogger("pricehound.entity_matcher")

# 1. Brand Ecosystems & Sub-Brand Resolution Matrix
BRAND_ECOSYSTEMS: Dict[str, Set[str]] = {
    "microsoft": {"xbox", "surface", "lumia", "microsoft", "zune"},
    "sony": {"playstation", "ps5", "ps4", "ps3", "bravia", "xperia", "walkman", "inzone", "sony"},
    "nintendo": {"switch", "gameboy", "ds", "wii", "nintendo", "amiibo"},
    "nvidia": {"geforce", "rtx", "gtx", "shield", "nvidia", "titan"},
    "amd": {"radeon", "ryzen", "threadripper", "epyc", "amd"},
    "intel": {"core", "arc", "xeon", "pentium", "celeron", "intel", "i3", "i5", "i7", "i9"},
    "apple": {"iphone", "ipad", "macbook", "imac", "mac", "airpods", "apple", "watch"},
    "samsung": {"galaxy", "odyssey", "exynos", "samsung", "qled"},
    "google": {"pixel", "nest", "chromecast", "google", "fitbit"},
    "nike": {"vomero", "air max", "jordan", "dunk", "pegasus", "invincible", "metcon", "vaporfly", "alphafly", "nike"},
    "puma": {"nitro", "foreverrun", "velocity", "deviate", "electrify", "suede", "puma"},
    "adidas": {"ultraboost", "superstar", "stan smith", "adizero", "samba", "gazelle", "nmd", "yeezy", "adidas"},
    "asus": {"rog", "tuf", "strix", "zenbook", "vivobook", "asus", "prime"},
    "msi": {"ventus", "gaming x", "suprim", "katana", "stealth", "raider", "msi", "mag", "mpg"},
    "gigabyte": {"aorus", "eagle", "windforce", "gaming oc", "aero", "gigabyte"},
    "zotac": {"amp", "trinity", "twin edge", "zotac"},
    "corsair": {"vengeance", "dominator", "k70", "k100", "hs80", "corsair", "scimitar"},
    "logitech": {"lightspeed", "g pro", "mx master", "mx keys", "logitech", "astros"},
    "razer": {"deathadder", "viper", "blackwidow", "huntsman", "kraken", "barracuda", "razer", "blade"},
    "steelseries": {"arctis", "apex", "aerox", "rival", "steelseries"},
    "sony interactive entertainment": {"playstation", "ps5", "ps4", "sony", "dualshock", "dualsense"},
}

# 2. Accessory Keywords (Negative indicators for standalone hardware/consoles)
ACCESSORY_KEYWORDS: Set[str] = {
    "controller", "gamepad", "joystick", "headset", "headphone", "earphone",
    "earbuds", "skin", "decal", "sticker", "case", "cover", "sleeve", "bag",
    "stand", "mount", "bracket", "dock", "docking station", "charging dock",
    "charger", "power adapter", "power supply", "cable", "cord", "hdmi cable",
    "grip", "grips", "thumbstick", "analog stick", "battery", "battery pack",
    "cooling fan", "cooler", "faceplate", "shell", "carrying case", "screen protector",
    "steering wheel", "pedal", "shifter", "remote", "media remote", "play & charge",
    "strike pack", "back button", "adapter", "converter", "dongle"
}

# 3. Product Category Indicators
PRODUCT_TYPES = {
    "console": ["console", "gaming system", "gaming console", "bundle", "starter pack"],
    "accessory": list(ACCESSORY_KEYWORDS),
    "gpu": ["graphics card", "graphic card", "video card", "gpu", "geforce", "radeon"],
    "shoe": ["shoes", "shoe", "sneakers", "sneaker", "running shoe", "footwear", "cleats", "boots"],
    "phone": ["smartphone", "phone", "mobile phone", "cell phone"],
    "laptop": ["laptop", "notebook", "ultrabook", "macbook"],
    "air_fryer": ["air fryer", "airfryer", "deep fryer"],
}

# 4. Hardware Model Distinct Regex Patterns
CONSOLE_SERIES_X_REGEX = re.compile(r"\b(?:xbox\s*series\s*x|series\s*x)\b", re.IGNORECASE)
CONSOLE_SERIES_S_REGEX = re.compile(r"\b(?:xbox\s*series\s*s|series\s*s)\b", re.IGNORECASE)
CONSOLE_XBOX_ONE_REGEX = re.compile(r"\b(?:xbox\s*one\s*[xs]?|xbox\s*one)\b", re.IGNORECASE)
CONSOLE_XBOX_360_REGEX = re.compile(r"\b(?:xbox\s*360)\b", re.IGNORECASE)

CONSOLE_PS5_REGEX = re.compile(r"\b(?:playstation\s*5|ps5)\b", re.IGNORECASE)
CONSOLE_PS4_REGEX = re.compile(r"\b(?:playstation\s*4|ps4)\b", re.IGNORECASE)
CONSOLE_PS5_DIGITAL_REGEX = re.compile(r"\b(?:digital\s*edition|all-digital|digital\s*only)\b", re.IGNORECASE)
CONSOLE_PS5_DISC_REGEX = re.compile(r"\b(?:disc\s*edition|standard\s*edition|disc\s*version)\b", re.IGNORECASE)

CONSOLE_SWITCH_OLED_REGEX = re.compile(r"\b(?:switch\s*oled|oled\s*model)\b", re.IGNORECASE)
CONSOLE_SWITCH_LITE_REGEX = re.compile(r"\b(?:switch\s*lite)\b", re.IGNORECASE)
CONSOLE_SWITCH_STD_REGEX = re.compile(r"\b(?:nintendo\s*switch)\b", re.IGNORECASE)

GPU_MODEL_REGEX = re.compile(r"\b(?:rtx|gtx|rx)\s*(\d{4})\s*(ti\s*super|super|ti|xtx|xt)?\b", re.IGNORECASE)
VRAM_REGEX = re.compile(r"\b(\d{1,2})\s*(?:gb|g)\s*(?:gddr\d[x]?)?\b", re.IGNORECASE)


ROMAN_NUMS = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7"}


class EntitySignature:
    """Structured representation of a product's model, category, brand ecosystem, and specs."""

    def __init__(self, raw_title: str, brand: Optional[str] = None):
        self.raw_title = raw_title.strip()
        self.title_lower = self.raw_title.lower()
        self.brand = (brand or "").lower().strip()
        self.tokens = set(re.findall(r"\b[a-zA-Z0-9]+\b", self.title_lower))
        
        # Analyze entity dimensions
        self.is_accessory = self._detect_is_accessory()
        self.console_model = self._detect_console_model()
        self.gpu_model, self.gpu_suffix = self._detect_gpu_model()
        self.vram_gb = self._detect_vram()
        self.ecosystem_brands = self._resolve_ecosystem_brands()
        self.model_codes = self._detect_model_codes()
        self.audio_form_factor = self._detect_audio_form_factor()

    def _detect_audio_form_factor(self) -> Optional[str]:
        t = self.title_lower
        if any(k in t for k in ["earbuds", "earbud", "in-ear", "in ear", "tws", "airpods", "wf-", "buds"]):
            return "in_ear"
        if any(k in t for k in ["over-ear", "over ear", "on-ear", "on ear", "headphone", "headphones", "headset", "wh-", "ch-", "xb-"]):
            return "over_ear"
        return None

    def _detect_model_codes(self) -> Set[str]:
        title_clean = re.sub(r'[/\\()\[\],]', ' ', self.title_lower)
        codes = set()
        
        # 1. Alphanumeric tokens with both letters and digits (e.g. 1000xm5, ch720n, qc45, rtx5060, wh1000xm5)
        raw_tokens = re.findall(r'\b[a-z0-9]+(?:-[a-z0-9]+)*\b', title_clean)
        for tok in raw_tokens:
            no_hyphen = tok.replace('-', '')
            if any(c.isdigit() for c in no_hyphen) and any(c.isalpha() for c in no_hyphen):
                if re.match(r'^\d+(?:gb|tb|mb|g|hz|khz|w|v|mah|mm|cm|m|inch|in|k|p|fps)$', no_hyphen):
                    continue
                codes.add(no_hyphen)
                sub_m = re.search(r'(?:xm\d+|ch\d+|xb\d+|qc\d+|gtx\d+|rtx\d+|rx\d+|i\d-\d+|r\d-\d+)', no_hyphen)
                if sub_m:
                    codes.add(sub_m.group(0))

        # 2. Product line + model number pairs (e.g. QuietComfort 45, AirPods 3, Pixel 8, Galaxy S24, RTX 4070, iPad 10)
        line_pattern = r'\b(quietcomfort|qc|airpods|pixel|galaxy|iphone|rtx|gtx|rx|ryzen|core|oled|qled|wh|wf|ch|xb|surface|ipad|macbook|watch|vomero|pegasus|ultra|pro|plus|max|mini|lite)\s+([a-z0-9]+)(?:\s+(ii|iii|iv|v|vi|vii))?\b'
        for match in re.finditer(line_pattern, title_clean):
            prefix = match.group(1)
            num = match.group(2)
            suffix = match.group(3)
            if prefix == "quietcomfort":
                prefix = "qc"
            if suffix and suffix in ROMAN_NUMS:
                num = f"{num}_{ROMAN_NUMS[suffix]}"
            codes.add(f"{prefix}_{num}")
            codes.add(f"{prefix}{num}")

        # 3. Series / Generation markers (e.g. XM5, Gen 2, Gen 3, Mark IV)
        series_matches = re.findall(r'\b(?:xm\s*(\d+)|mark\s*([ivx\d]+)|gen\s*(\d+)|mk\s*([ivx\d]+))\b', title_clean)
        for sm in series_matches:
            for val in sm:
                if val:
                    val_clean = ROMAN_NUMS.get(val, val)
                    codes.add(f"series_{val_clean}")

        return codes


    def _detect_is_accessory(self) -> bool:
        """
        Determines if the product is primarily an accessory (e.g. controller, headset, skin, dock).
        Handles compound titles like 'Xbox Wireless Controller for Xbox Series X'.
        """
        # If the title explicitly starts with or features accessory primary nouns
        for kw in ACCESSORY_KEYWORDS:
            pattern = rf"\b{re.escape(kw)}\b"
            if re.search(pattern, self.title_lower):
                # Ensure it's not a bundle console with "includes wireless controller"
                if "console" in self.title_lower or "gaming system" in self.title_lower:
                    if re.search(r"\b(?:includes?|with|bundle\s*with)\b.*controller", self.title_lower):
                        return False
                    # Check if 'controller' appears before 'for xbox/ps5' (e.g. 'controller for xbox')
                    if re.search(r"\bcontroller\b.*?\b(?:for|compatible\s*with)\b", self.title_lower):
                        return True
                    # Check if console is the main subject
                    if self.title_lower.startswith("xbox") and "console" in self.title_lower:
                        return False
                return True
        return False

    def _detect_console_model(self) -> Optional[str]:
        """Extracts the precise console hardware generation/edition."""
        t = self.title_lower
        if CONSOLE_SERIES_X_REGEX.search(t):
            return "xbox_series_x"
        if CONSOLE_SERIES_S_REGEX.search(t):
            return "xbox_series_s"
        if CONSOLE_XBOX_ONE_REGEX.search(t):
            return "xbox_one"
        if CONSOLE_XBOX_360_REGEX.search(t):
            return "xbox_360"

        if CONSOLE_PS5_REGEX.search(t):
            if CONSOLE_PS5_DIGITAL_REGEX.search(t):
                return "ps5_digital"
            return "ps5"
        if CONSOLE_PS4_REGEX.search(t):
            return "ps4"

        if CONSOLE_SWITCH_OLED_REGEX.search(t):
            return "switch_oled"
        if CONSOLE_SWITCH_LITE_REGEX.search(t):
            return "switch_lite"
        if CONSOLE_SWITCH_STD_REGEX.search(t):
            return "switch_standard"

        return None

    def _detect_gpu_model(self) -> Tuple[Optional[str], Optional[str]]:
        """Extracts GPU family number (e.g. 3060, 4070, 5090) and suffix (ti, super, xt)."""
        m = GPU_MODEL_REGEX.search(self.title_lower)
        if m:
            num = m.group(1)
            suffix = re.sub(r"\s+", "", m.group(2).lower()) if m.group(2) else None
            return num, suffix
        return None, None

    def _detect_vram(self) -> Optional[int]:
        """Extracts VRAM amount in GB."""
        m = VRAM_REGEX.search(self.title_lower)
        if m:
            try:
                v = int(m.group(1))
                if 2 <= v <= 128:
                    return v
            except ValueError:
                pass
        return None

    def _resolve_ecosystem_brands(self) -> Set[str]:
        """Resolves all matching primary and sub-brand ecosystem tokens."""
        detected = set()
        if self.brand:
            detected.add(self.brand)
            for parent, eco in BRAND_ECOSYSTEMS.items():
                if self.brand == parent or self.brand in eco:
                    detected.add(parent)
                    detected.update(eco)

        for parent, eco in BRAND_ECOSYSTEMS.items():
            for member in eco:
                if f" {member} " in f" {self.title_lower} " or member in self.tokens:
                    detected.add(parent)
                    detected.update(eco)
                    break

        return detected


def are_brands_compatible(target_sig: EntitySignature, cand_sig: EntitySignature) -> bool:
    """
    Validates brand compatibility across ecosystems.
    e.g. Target brand 'Microsoft' matches candidate title containing 'Xbox'.
    Target brand 'Nike' will NEVER match 'Adidas' or 'Puma'.
    """
    if not target_sig.ecosystem_brands or not cand_sig.ecosystem_brands:
        return True

    # Check for direct overlap in resolved ecosystem sets
    overlap = target_sig.ecosystem_brands & cand_sig.ecosystem_brands
    if overlap:
        return True

    # Check for explicit brand conflict (e.g. Sony vs Microsoft, Nike vs Puma)
    major_brands = {"microsoft", "sony", "nintendo", "nvidia", "amd", "apple", "samsung", "google", "nike", "puma", "adidas"}
    t_majors = target_sig.ecosystem_brands & major_brands
    c_majors = cand_sig.ecosystem_brands & major_brands

    if t_majors and c_majors and not (t_majors & c_majors):
        return False

    return True


def is_exact_entity_match(target_title: str, candidate_title: str, target_brand: Optional[str] = None) -> Tuple[float, bool]:
    """
    Evaluates whether candidate_title represents the exact same product entity as target_title.
    
    Strict Invariants:
    1. Accessory Segregation: Hardware consoles NEVER match accessories (controllers, headsets, cables).
    2. Console Hardware Exclusion: Series X != Series S != Xbox One, PS5 != PS4 != PS5 Digital.
    3. GPU & Spec Invariance: RTX 3060 != RTX 3050, 3060 12GB != 3060 8GB, 3060 Ti != 3060.
    4. Ecosystem Brand Resolution: Microsoft <-> Xbox, Sony <-> PlayStation.
    5. Token Relevance & Containment Score >= 0.35.
    
    Returns:
        (similarity_score: float, is_valid: bool)
    """
    if not target_title or not candidate_title:
        return 0.0, False

    t_sig = EntitySignature(target_title, target_brand)
    c_sig = EntitySignature(candidate_title)

    # 1. Invariant: Accessory Segregation
    # Reject third-party protective cases/pouches/skins when searching for actual device
    protective_pattern = r'\b(?:pouch|cover|sleeve|case|skin|strap|stand|holder|protector|film|sticker|decal|cleaner|brush)\s+(?:for|compatible\s+with)\b'
    if re.search(protective_pattern, candidate_title.lower()) and not re.search(protective_pattern, target_title.lower()):
        return 0.0, False

    # If target is hardware (not an accessory), candidate MUST NOT be an accessory
    if not t_sig.is_accessory and c_sig.is_accessory:
        return 0.0, False
    # If target is an accessory, candidate MUST NOT be a standalone console/hardware system
    if t_sig.is_accessory and not c_sig.is_accessory and c_sig.console_model:
        return 0.0, False

    # 2. Invariant: Console Hardware Model Mutual Exclusion
    # When matching actual hardware consoles:
    if not t_sig.is_accessory and not c_sig.is_accessory:
        if t_sig.console_model or c_sig.console_model:
            if t_sig.console_model != c_sig.console_model:
                # Explicit console model mismatch (e.g. Series X vs Series S, PS5 vs PS4)
                return 0.0, False
    elif t_sig.is_accessory and c_sig.is_accessory:
        # When both are accessories, ensure they don't target conflicting platforms (e.g. PS5 controller vs Xbox controller)
        if t_sig.console_model and c_sig.console_model:
            # Check major console family: xbox vs playstation vs switch
            t_fam = t_sig.console_model.split("_")[0]
            c_fam = c_sig.console_model.split("_")[0]
            if t_fam != c_fam:
                return 0.0, False

    # 3. Invariant: GPU Number & Suffix Invariance
    if t_sig.gpu_model or c_sig.gpu_model:
        if t_sig.gpu_model != c_sig.gpu_model:
            return 0.0, False
        if t_sig.gpu_suffix != c_sig.gpu_suffix:
            return 0.0, False

    # 4. Invariant: VRAM Memory Size Invariance (if both specify VRAM)
    if t_sig.vram_gb and c_sig.vram_gb:
        if t_sig.vram_gb != c_sig.vram_gb:
            return 0.0, False

    # 5. Invariant: Model Code & Series Invariance (e.g. WH-1000XM5 != WH-CH720N, QC45 != QC35)
    if t_sig.model_codes and c_sig.model_codes:
        has_overlap = False
        for t_c in t_sig.model_codes:
            for c_c in c_sig.model_codes:
                if t_c == c_c or t_c in c_c or c_c in t_c:
                    has_overlap = True
                    break
            if has_overlap:
                break
        if not has_overlap:
            return 0.0, False

    # 6. Invariant: Audio Form Factor Mutual Exclusion (over-ear headphones vs in-ear earbuds)
    if t_sig.audio_form_factor and c_sig.audio_form_factor:
        if t_sig.audio_form_factor != c_sig.audio_form_factor:
            return 0.0, False

    # 7. Invariant: Brand Ecosystem Compatibility
    if not are_brands_compatible(t_sig, c_sig):
        return 0.0, False

    # 8. Multi-Metric Token Similarity & Containment

    stop_words = {
        "a", "an", "the", "and", "or", "for", "with", "in", "on", "at", "to", "by", "of", "from",
        "is", "up", "edition", "gen", "series", "includes", "new", "authentic", "official", "original"
    }
    t_filtered = t_sig.tokens - stop_words
    c_filtered = c_sig.tokens - stop_words

    if not t_filtered or not c_filtered:
        return 0.0, False

    intersection = t_filtered & c_filtered
    if not intersection:
        return 0.0, False

    union_len = len(t_filtered | c_filtered)
    min_len = min(len(t_filtered), len(c_filtered))
    if union_len == 0 or min_len == 0:
        return 0.0, False

    jaccard = len(intersection) / union_len
    containment = len(intersection) / min_len

    score = round((0.35 * jaccard) + (0.65 * containment), 3)
    is_valid = score >= 0.35

    return score, is_valid
