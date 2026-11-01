"""

PriceHound Gen 6 — Hardened Entity Matcher & Invariant Validation Engine.

Zero-Tolerance Rule: Never match accessories with hardware, never match conflicting

models (Series X vs Series S, PS5 vs PS4, 3060 vs 3050, 12GB vs 8GB, WH-1000XM5 vs WH-CH720N),

never match different conditions (New vs Refurbished/Renewed), never match conflicting

storage capacities (256GB vs 512GB vs 1TB), never match camera bundles with body-only,

and correctly resolve brand-ecosystem relationships.

"""



import re

import logging

from typing import Dict, Optional, Tuple, Set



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

    "bose": {"quietcomfort", "qc", "soundlink", "bose", "ultra"},

    "sennheiser": {"momentum", "accentum", "hd", "sennheiser", "cx"},

    "sony interactive entertainment": {"playstation", "ps5", "ps4", "sony", "dualshock", "dualsense"},

    "onn": {"onn", "walmart"},

    "carors": {"carors"},

    "roku": {"roku", "express", "streambar"},

    "amazon": {"amazon", "echo", "kindle", "fire tv", "firetv", "fire stick", "alexa"},

    "anker": {"anker", "soundcore", "eufy", "nebula"},

    "logitech": {"logitech", "logi", "astro"},

    "razer": {"razer"},

    "asus": {"asus", "rog", "tuf"},

    "dell": {"dell", "alienware"},

    "hp": {"hp", "omen", "victus"},

    "lenovo": {"lenovo", "thinkpad", "legion"},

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



# Condition Keywords

CONDITION_KEYWORDS = {

    "refurbished": "refurbished",

    "renewed": "refurbished",

    "pre-owned": "used",

    "used": "used",

    "open-box": "open_box",

    "open box": "open_box",

    "b-stock": "refurbished",

    "recertified": "refurbished",

    "reconditioned": "refurbished"

}



# Hardware Model Regex Patterns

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



GPU_MODEL_REGEX = re.compile(r"\b(?:rtx|gtx|geforce|radeon|rx)\s*(\d{4})\s*(ti\s*super|super|ti|xtx|xt|gre)?\b", re.IGNORECASE)

VRAM_REGEX = re.compile(r"\b(\d{1,2})\s*(?:gb|g)\s*(?:gddr\d[x]?)?\b", re.IGNORECASE)



ROMAN_NUMS = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7"}





from app.scraper.entity_invariants import conflict as _invariant_conflict  # noqa: E402





def are_model_codes_conflicting(codes1: Set[str], codes2: Set[str]) -> bool:

    """

    Detects if two sets of alphanumeric model codes represent conflicting model variants or generations.

    e.g.:

      - 5800xt vs 5800x -> True (Conflict)

      - 5800xt vs 5800x3d -> True (Conflict)

      - 5800x vs 5800x3d -> True (Conflict)

      - 4070 vs 4070ti -> True (Conflict)

      - 4070ti vs 4070super -> True (Conflict)

      - 1000xm5 vs 1000xm4 -> True (Conflict)

      - c3 vs c4 -> True (Conflict)

      - 5800xt vs 5800xt -> False (Exact match)

    """

    if not codes1 or not codes2:

        return False



    # Codes present in both titles agree by definition. Comparing a title's codes with each other ("4ever" vs "4in1" from the same

    # Graco title) rejected a product against its own listing; only the codes unique to each side can conflict.

    codes1, codes2 = codes1 - codes2, codes2 - codes1

    if not codes1 or not codes2:

        return False



    for c1 in codes1:

        m1 = re.search(r'^([a-z]*?)(\d+)([a-z0-9]*)$', c1)

        if not m1:

            continue

        p1, n1, s1 = m1.group(1), m1.group(2), m1.group(3)

        if s1 in ["gb", "tb", "mb", "hz", "w", "v", "mah"]:

            continue



        for c2 in codes2:

            m2 = re.search(r'^([a-z]*?)(\d+)([a-z0-9]*)$', c2)

            if not m2:

                continue

            p2, n2, s2 = m2.group(1), m2.group(2), m2.group(3)

            if s2 in ["gb", "tb", "mb", "hz", "w", "v", "mah"]:

                continue



            # If both share the exact same numeric base (e.g. 5800, 4070, 1000, 14700)

            if n1 == n2:

                if not p1 or not p2 or p1 == p2 or p1 in p2 or p2 in p1:

                    s1_norm = s1.strip('_')

                    s2_norm = s2.strip('_')

                    if s1_norm != s2_norm:

                        return True



    return False





class EntitySignature:

    """Structured representation of a product's model, condition, storage, category, and specs."""



    def __init__(self, raw_title: str, brand: Optional[str] = None):

        self.raw_title = raw_title.strip()

        t_low = self.raw_title.lower()

        # Unify separated CPU/GPU suffixes (e.g. 5800X 3D -> 5800x3d, 5800 XT -> 5800xt, 4070 Ti -> 4070ti)

        t_low = re.sub(r'\b(\d{4}[a-z]?)\s+(3d|xt|ti|super|gre)\b', r'\1\2', t_low)

        self.title_lower = t_low

        self.brand = (brand or "").lower().strip()

        self.tokens = set(re.findall(r"\b[a-zA-Z0-9]+\b", self.title_lower))

        

        # Analyze entity dimensions

        self.condition = self._detect_condition()

        self.storage_gb = self._detect_storage()

        self.ram_gb = self._detect_ram()

        self.size = self._detect_size()

        self.is_accessory = self._detect_is_accessory()

        self.is_body_only = bool(re.search(r"\b(?:body\s*only|camera\s*body)\b", self.title_lower))

        self.is_lens_bundle = bool(re.search(r"\b(?:with\s+\d+-\d+mm|lens\s*kit|\+\s*\d+-\d+mm\s*lens|bundle\s*with\s*lens)\b", self.title_lower))

        self.chip_tier = self._detect_chip_tier()

        self.cpu_specs = self._detect_cpu_specs()

        self.ram_specs = self._detect_ram_specs()

        self.motherboard_chipset = self._detect_motherboard_chipset()

        self.display_tech = self._detect_display_tech()

        self.tv_model = self._detect_tv_model()

        self.phone_tier = self._detect_phone_tier()

        self.console_model = self._detect_console_model()

        self.gpu_model, self.gpu_suffix = self._detect_gpu_model()

        self.vram_gb = self._detect_vram()

        self.ecosystem_brands = self._resolve_ecosystem_brands()

        self.model_codes = self._detect_model_codes()

        self.audio_form_factor = self._detect_audio_form_factor()



    def _detect_condition(self) -> str:

        for kw, cond in CONDITION_KEYWORDS.items():

            if re.search(rf"\b{re.escape(kw)}\b", self.title_lower):

                return cond

        return "new"



    def _detect_size(self) -> Optional[str]:

        # Detect footwear / apparel sizing e.g. "size 10", "size 11", "size 10.5", "sz 10", "US 10", "UK 9"

        size_m = re.search(r"\b(?:size|sz|us\s*size|uk\s*size|eu\s*size)\s*[:#]?\s*(\d+(?:\.\d+)?)\b", self.title_lower)

        if size_m:

            return size_m.group(1)

        return None



    def _detect_storage(self) -> Optional[int]:

        # Avoid matching RAM or battery (e.g. 16GB RAM, 5000mAh)

        # 1. Slash notation 16gb/512gb or 32gb/1tb

        slash_m = re.search(r"\b(\d+)\s*(?:gb|g)\s*/\s*(\d+)\s*(gb|tb|g|t)?\b", self.title_lower)

        if slash_m:

            try:

                val = int(slash_m.group(2))

                unit = (slash_m.group(3) or "").lower()

                if "t" in unit:

                    return val * 1024

                return val

            except ValueError:

                pass



        # 2. TB storage (e.g. 1TB, 2TB)

        tb_m = re.search(r"\b(\d+)\s*tb\b", self.title_lower)

        if tb_m:

            try:

                return int(tb_m.group(1)) * 1024

            except ValueError:

                pass

        

        # 3. Explicit storage keywords (e.g. 8GB storage, Storage 32GB, 32GB ROM, 64GB SSD)

        storage_kw_m = re.search(r"\b(?:storage|rom|emmc|internal\s*storage)\s*(\d+)\s*(?:gb|g)?\b|\b(\d+)\s*(?:gb|g)?\s*(?:storage|rom|emmc|internal\s*storage)\b", self.title_lower)

        if storage_kw_m:

            try:

                s_val = int(storage_kw_m.group(1) or storage_kw_m.group(2))

                if 4 <= s_val <= 4096:

                    return s_val

            except ValueError:

                pass



        # 4. GB storage (e.g. 8GB, 16GB, 32GB, 64GB, 128GB, 256GB, 512GB)

        gb_matches = re.finditer(r"\b(\d+)\s*gb\b", self.title_lower)

        for m in gb_matches:

            val = int(m.group(1))

            # Check context to ensure it's not RAM

            end_pos = m.end()

            trailing = self.title_lower[end_pos:end_pos+10]

            start_pos = m.start()

            preceding = self.title_lower[max(0, start_pos-10):start_pos]

            if "ram" not in trailing and "memory" not in trailing and "ram" not in preceding:

                if val in [8, 16, 32, 64, 128, 256, 512, 1024, 2048]:

                    return val

        return None



    def _detect_ram(self) -> Optional[int]:

        # 1. Slash notation: e.g. 16gb/512gb, 32gb/1tb

        slash_m = re.search(r"\b(\d+)\s*(?:gb|g)\s*/\s*(\d+)\s*(?:gb|tb|g|t|ssd|hdd)?\b", self.title_lower)

        if slash_m:

            try:

                return int(slash_m.group(1))

            except ValueError:

                pass

        # 2. Explicit RAM designation: e.g. 16GB RAM, 2GB RAM, Ram 4GB, 32GB Unified Memory

        ram_m = re.search(r"\b(?:ram\s*(\d+)\s*(?:gb|g)?|(\d+)\s*(?:gb|g)?\s*(?:ram|unified\s*memory|memory|ddr\d|lpddr\d))\b", self.title_lower)

        if ram_m:

            try:

                val = int(ram_m.group(1) or ram_m.group(2))

                if 1 <= val <= 128:

                    return val

            except ValueError:

                pass

        return None



    def _detect_cpu_specs(self) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:

        t = self.title_lower

        

        # 1. AMD Ryzen Processors

        if "ryzen" in t or ("amd" in t and any(k in t for k in ["5800", "5700", "5600", "7800", "7700", "7600", "7900", "7950", "9800", "9700", "9600", "9900", "9950", "3600", "3700", "3800", "3900"])):

            has_3d_vcache = bool(re.search(r"\b(?:3d\s*v-cache|v-cache|3d\s*cache)\b", t))

            m = re.search(r"\b([1-9]\d{3})(?:[- ]*(x3d|x[ -]?3d|xt|x[ -]?t|x|g|ge|f))?\b", t)

            ryzen_m = re.search(r"\bryzen\s*(?:ai\s*)?[3579]\s*(?:pro\s*)?", t)

            if ryzen_m:

                # laptop titles say "Ryzen 9, RTX 4060, 2023": only a number directly after the tier is a CPU model

                after = re.match(r"([1-9]\d{3})", t[ryzen_m.end():ryzen_m.end() + 5])

                m = re.search(r"\b([1-9]\d{3})(?:[- ]*(x3d|x[ -]?3d|xt|x[ -]?t|x|g|ge|f))?\b", t[ryzen_m.end():]) if after else None

            if m:

                num = m.group(1)

                raw_suf = (m.group(2) or "").replace("-", "").replace(" ", "")

                

                if has_3d_vcache or "3d" in raw_suf:

                    suffix = "x3d"

                elif "xt" in raw_suf:

                    suffix = "xt"

                elif raw_suf == "x":

                    suffix = "x"

                elif raw_suf in ["g", "ge"]:

                    suffix = "g"

                elif raw_suf == "f":

                    suffix = "f"

                else:

                    if re.search(rf"\b{num}\b.*?x3d\b", t):

                        suffix = "x3d"

                    elif re.search(rf"\b{num}\b.*?xt\b", t):

                        suffix = "xt"

                    else:

                        suffix = "std"

                        

                tier_m = re.search(r"\bryzen\s*([3579])\b", t)

                if tier_m:

                    tier = f"r{tier_m.group(1)}"

                else:

                    second_digit = num[1]

                    if second_digit in ["8", "7"]:

                        tier = "r7"

                    elif second_digit == "9":

                        tier = "r9"

                    elif second_digit == "6":

                        tier = "r5"

                    else:

                        tier = "r_unknown"

                        

                return ("amd", tier, num, suffix)



        # 2. Intel Core Processors

        intel_m = re.search(r"\b(?:core\s*(?:ultra\s*)?(i[3579]|\d))[- ]*(\d{3,5})\s*(ks|kf|k|f|t)?\b", t)

        if intel_m:

            tier = intel_m.group(1)

            num = intel_m.group(2)

            suf = intel_m.group(3) or "std"

            return ("intel", tier, num, suf)



        # 3. Apple Silicon

        apple_m = re.search(r"\b(m[1-4])\s*(pro|max|ultra)?\b", t)

        if apple_m:

            base = apple_m.group(1)

            mod = apple_m.group(2) or "std"

            return ("apple", base, base, mod)



        return None



    def _detect_chip_tier(self) -> Optional[str]:

        specs = self._detect_cpu_specs()

        if specs:

            brand, tier, num, suf = specs

            if brand == "amd":

                return f"amd_ryzen_{tier}_{num}_{suf}"

            elif brand == "intel":

                return f"intel_core_{tier}_{num}_{suf}"

            elif brand == "apple":

                return f"apple_silicon_{tier}_{suf}"

        return None



    def _detect_ram_specs(self) -> Tuple[Optional[str], Optional[int], Optional[int]]:

        t = self.title_lower

        gen_m = re.search(r"\b(ddr5|ddr4|ddr3|lpddr5[x]?|lpddr4[x]?)\b", t)

        gen = gen_m.group(1).replace("x", "") if gen_m else None



        speed = None

        speed_m = re.search(r"\b([3-8]\d{3})\s*(?:mhz|mt/s|mtps|speed)\b", t) or re.search(r"\bddr[45]-([3-8]\d{3})\b", t)

        if speed_m:

            try:

                speed = int(speed_m.group(1))

            except ValueError:

                pass



        cas = None

        cas_m = re.search(r"\bcl\s*(\d{2})\b", t) or re.search(r"\bc(\d{2})\s*(?:timing|latency|\d{2}-\d{2})?\b", t)

        if cas_m:

            try:

                val = int(cas_m.group(1))

                if 10 <= val <= 50:

                    cas = val

            except ValueError:

                pass



        return (gen, speed, cas)



    def _detect_motherboard_chipset(self) -> Optional[str]:

        t = self.title_lower

        if any(w in t for w in ["motherboard", "mobo", "mainboard", "gaming wifi", "rog", "strix", "tuf", "aorus", "tomahawk", "proart", "taichi"]):

            m = re.search(r"\b(b650e|b650|x670e|x670|x870e|x870|a620|b550|x570|z790|z890|z690|b760|b660|h610)\b", t)

            if m:

                return m.group(1)

        return None



    def _detect_display_tech(self) -> Optional[str]:

        t = self.title_lower

        if any(w in t for w in ["tv", "television", "monitor", "display", "screen"]):

            if "qd-oled" in t or "qdoled" in t:

                return "qd_oled"

            if "oled" in t or "woled" in t:

                return "oled"

            if "mini-led" in t or "miniled" in t:

                return "mini_led"

            if "qled" in t or "qned" in t:

                return "qled"

        return None



    def _detect_tv_model(self) -> Optional[str]:

        t = self.title_lower

        if any(w in t for w in ["tv", "television", "oled", "qled", "bravia"]):

            m_lg = re.search(r"\b([cgb][1-4])\b", t)

            if m_lg:

                return f"lg_{m_lg.group(1)}"

            m_sam = re.search(r"\b(s9\d[cd]|qn\d{2}[cd])\b", t)

            if m_sam:

                return f"samsung_{m_sam.group(1)}"

        return None



    def _detect_phone_tier(self) -> Optional[str]:

        t = self.title_lower

        # Whole-word tests: the old substring tests matched "protein", "professional", "coffee", "feature", "ultraviolet" and

        # the "+" in "Fitness + Health", assigning phone tiers to products that are not phones.

        if re.search(r"\bpro\s*max\b", t):

            return "pro_max"

        if re.search(r"\bpro\b", t) and not re.search(r"\bmax\b", t):

            return "pro"

        if re.search(r"\bplus\b", t) or re.search(r"(?<=[0-9a-z])\+(?=\s|$|[),/-])", t) and re.search(r"\d\+", t):

            return "plus"

        if re.search(r"\bultra\b", t):

            return "ultra"

        if re.search(r"\bfe\b", t) or "fan edition" in t:

            return "fe"

        if re.search(r"\bpixel\s*\d+a\b", t):

            return "pixel_a"

        if re.search(r"\bmini\b", t):

            return "mini"

        return "base"



    def _detect_audio_form_factor(self) -> Optional[str]:

        t = self.title_lower

        if any(k in t for k in ["earbuds", "earbud", "in-ear", "in ear", "tws", "airpods", "wf-", "buds"]):

            return "in_ear"

        if any(k in t for k in ["over-ear", "over ear", "on-ear", "on ear", "headphone", "headphones", "headset", "wh-", "ch-", "xb-", "quietcomfort"]):

            return "over_ear"

        return None



    def _detect_model_codes(self) -> Set[str]:

        title_clean = re.sub(r'[/\\()\[\],]', ' ', self.title_lower)

        codes = set()

        

        raw_tokens = re.findall(r'\b[a-z0-9]+(?:-[a-z0-9]+)*\b', title_clean)

        for tok in raw_tokens:

            no_hyphen = tok.replace('-', '')

            if any(c.isdigit() for c in no_hyphen) and any(c.isalpha() for c in no_hyphen):

                if re.match(r'^\d+(?:gb|tb|mb|g|hz|khz|w|v|mah|mm|cm|m|inch|in|k|p|fps)$', no_hyphen):

                    continue

                if no_hyphen in ["oledevo", "oled_evo", "4kuhd", "8kuhd", "hdr10"]:

                    continue

                codes.add(no_hyphen)

                sub_m = re.search(r'(?:xm\d+|ch\d+|xb\d+|qc\d+|gtx\d+|rtx\d+|rx\d+|i\d-\d+|r\d-\d+)', no_hyphen)

                if sub_m:

                    codes.add(sub_m.group(0))



        line_pattern = r'\b(quietcomfort|qc|airpods|pixel|galaxy|iphone|rtx|gtx|rx|ryzen|core|wh|wf|ch|xb|surface|ipad|macbook|watch|vomero|pegasus|ultra|pro|plus|max|mini|lite)\s+([a-z0-9]+)(?:\s+(ii|iii|iv|v|vi|vii))?\b'

        for match in re.finditer(line_pattern, title_clean):

            prefix = match.group(1)

            num = match.group(2)

            suffix = match.group(3)

            if num in ["evo", "tv", "uhd", "hdr", "4k", "8k"]:

                continue

            # "plus ssd" / "plus 1tb" / "pro series" are not model codes: for the variant words the next token must carry a

            # digit and must not be a capacity/unit (otherwise "970 EVO Plus 1TB" and "970 EVO Plus SSD" looked like conflicting models).

            if prefix in ("ultra", "pro", "plus", "max", "mini", "lite") and (

                not re.search(r"\d", num) or re.match(r"^\d+(?:gb|tb|mb|g|hz|w|v|mah|mm|cm|k|inch|in)$", num)

            ):

                continue

            if prefix == "quietcomfort":

                prefix = "qc"

            if suffix and suffix in ROMAN_NUMS:

                num = f"{num}_{ROMAN_NUMS[suffix]}"

            codes.add(f"{prefix}_{num}")

            codes.add(f"{prefix}{num}")



        series_matches = re.findall(r'\b(?:xm\s*(\d+)|mark\s*([ivx\d]+)|gen\s*(\d+)|mk\s*([ivx\d]+))\b', title_clean)

        for sm in series_matches:

            for val in sm:

                if val:

                    val_clean = ROMAN_NUMS.get(val, val)

                    codes.add(f"series_{val_clean}")



        return codes



    def _detect_is_accessory(self) -> bool:

        from app.scraper.entity_invariants import _FEATURE_PHRASE_RE

        text = _FEATURE_PHRASE_RE.sub(" ", self.title_lower)     # "Breakthrough Battery Life" describes a phone; it does not make it a battery

        for kw in ACCESSORY_KEYWORDS:

            pattern = rf"\b{re.escape(kw)}\b"

            if kw == "case" and re.search(r"\b(?:bezel|body|housing)\s+(?:and\s+)?case\b", self.title_lower):

                continue  # a watch's own "Bezel and Case" colour, not a case accessory

            if re.search(pattern, text):

                if "console" in self.title_lower or "gaming system" in self.title_lower:

                    if re.search(r"\b(?:includes?|with|bundle\s*with)\b.*controller", self.title_lower):

                        return False

                    if re.search(r"\bcontroller\b.*?\b(?:for|compatible\s*with)\b", self.title_lower):

                        return True

                    if self.title_lower.startswith("xbox") and "console" in self.title_lower:

                        return False

                return True

        return False



    def _detect_console_model(self) -> Optional[str]:

        t = self.title_lower

        if CONSOLE_SERIES_X_REGEX.search(t):

            if any(k in t for k in ["robot white", "white", "all-digital", "all digital", "digital edition", "digital-only", "digital only"]):

                return "xbox_series_x_digital_white"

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

        t = self.title_lower

        m = GPU_MODEL_REGEX.search(t)

        if m:

            num = m.group(1)

            raw_suf = m.group(2)

            suffix = re.sub(r"\s+", "", raw_suf.lower()) if raw_suf else "none"

            return num, suffix

        m2 = re.search(r"\b(5090|5080|5070|5060|4090|4080|4070|4060|3090|3080|3070|3060|7900|7800|7700|7600)\s*(ti\s*super|super|ti|xtx|xt|gre)?\b", t)

        if m2 and any(k in t for k in ["graphic", "gpu", "video card", "gaming", "edition", "oc", "ventus", "tuf", "asus", "msi", "gigabyte", "sapphire"]):

            num = m2.group(1)

            raw_suf = m2.group(2)

            suffix = re.sub(r"\s+", "", raw_suf.lower()) if raw_suf else "none"

            return num, suffix

        return None, None



    def _detect_vram(self) -> Optional[int]:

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

    if not target_sig.ecosystem_brands or not cand_sig.ecosystem_brands:

        return True



    overlap = target_sig.ecosystem_brands & cand_sig.ecosystem_brands

    if overlap:

        return True



    # If both sides have identified/explicit ecosystem brands and there is ZERO overlap, they are incompatible!

    return False





_GPU_BOARD_LINES = ("ventus", "shadow", "gaming x", "gaming trio", "suprim", "mag", "inspire", "expert", "tuf", "prime", "dual", "strix", "proart", "noctua", "windforce", "eagle",
                    "aorus", "gaming oc", "elite", "master", "pulse", "nitro", "red devil", "red dragon", "hellhound", "fighter", "challenger", "steel legend", "phantom", "taichi",
                    "twin edge", "amp", "founders edition", "slim", "aero", "ichill", "classified", "ftw3", "xc3", "black edition", "gamerock", "super jetstream", "palit")


_GPU_FAN_NOISE = re.compile(r"\b(?:dual|triple|twin)[ \t-]*(?:fans?|slot|bios|hdmi)\b|\b[23][ \t-]*x[ \t-]*(?:fans?|stormforce|windforce)\b")


def _gpu_board_lines(title: str) -> set:
    """Board-line names in a title ("ventus", "prime", ...). Marketing phrases that merely contain a line word ("Dual-Fan Thermal Design", "dual BIOS") are removed first, otherwise two
    different lines that both say "dual fan" would share the word "dual"."""
    lowered = _GPU_FAN_NOISE.sub(" ", title.lower())
    t = " " + re.sub(r"[^a-z0-9 ]+", " ", lowered) + " "
    return {line for line in _GPU_BOARD_LINES if f" {line} " in t}


def is_exact_entity_match(

    target_title: str,

    candidate_title: str,

    target_brand: Optional[str] = None,

    candidate_brand: Optional[str] = None

) -> Tuple[float, bool]:

    """

    Evaluates whether candidate_title represents the exact same product entity as target_title.

    

    Strict Invariants:

    1. Condition Invariance: New vs Refurbished/Renewed/Open Box/Used MUST REJECT.

    2. Storage / RAM Capacity Invariance: 256GB != 512GB != 1TB, 8GB RAM != 16GB RAM.

    3. Camera Bundle vs Body-Only: Body Only != with 28-70mm Lens Kit.

    4. Chipset & Processor Tier Invariance: M3 != M3 Pro != M3 Max, i5 != i7.

    5. Smartphone / Sub-Model Tier Invariance: Pixel 8 != Pixel 8a != Pixel 8 Pro.

    6. Accessory Segregation: Hardware consoles NEVER match accessories.

    7. Console Hardware Exclusion: Series X != Series S != Xbox One, PS5 != PS4.

    8. GPU & Spec Invariance: RTX 3060 != RTX 3050, 3060 12GB != 3060 8GB.

    9. Headphone / Audio Model Invariance: WH-1000XM5 != WH-CH720N.

    """

    if not target_title or not candidate_title:

        return 0.0, False



    t_sig = EntitySignature(target_title, target_brand)

    c_sig = EntitySignature(candidate_title, candidate_brand)



    # 0. General "different product" evidence the category rules below cannot see (other generation, audience, accessory, wired/wireless, ...)

    if _invariant_conflict(target_title, candidate_title, target_brand):

        return 0.0, False



    # 1. Invariant: Condition Invariance (New vs Refurbished/Renewed)

    if t_sig.condition != c_sig.condition:

        if t_sig.condition == "new" and c_sig.condition in ["refurbished", "used", "open_box"]:

            return 0.0, False

        if c_sig.condition == "new" and t_sig.condition in ["refurbished", "used", "open_box"]:

            return 0.0, False



    # 2. Invariant: Storage Capacity Invariance

    if t_sig.storage_gb and c_sig.storage_gb:

        if t_sig.storage_gb != c_sig.storage_gb:

            return 0.0, False



    # 3. Invariant: RAM Memory Invariance

    if t_sig.ram_gb and c_sig.ram_gb:

        if t_sig.ram_gb != c_sig.ram_gb:

            return 0.0, False



    # 4. Invariant: Camera Body-Only vs Lens Bundle

    if t_sig.is_body_only and c_sig.is_lens_bundle:

        return 0.0, False

    if t_sig.is_lens_bundle and c_sig.is_body_only:

        return 0.0, False



    # 5. Invariant: Model Code Conflict Invariance (e.g. 5800xt != 5800x, 4070 != 4070ti, c3 != c4)

    if are_model_codes_conflicting(t_sig.model_codes, c_sig.model_codes):

        return 0.0, False



    # 6. Invariant: CPU & Processor Invariance (AMD Ryzen 5800XT != 5800X3D != 5800X, Intel 14700K != 14700KF)

    if t_sig.cpu_specs and c_sig.cpu_specs:

        t_brand, t_tier, t_num, t_suf = t_sig.cpu_specs

        c_brand, c_tier, c_num, c_suf = c_sig.cpu_specs

        if t_brand != c_brand or t_num != c_num or t_suf != c_suf or t_tier != c_tier:

            return 0.0, False

    elif t_sig.chip_tier and c_sig.chip_tier:

        if t_sig.chip_tier != c_sig.chip_tier:

            return 0.0, False



    # 7. Invariant: RAM Memory Generation, Speed, and Timings (DDR5 != DDR4, 6000MHz != 5600MHz, CL30 != CL36)

    if t_sig.ram_specs and c_sig.ram_specs:

        t_gen, t_speed, t_cas = t_sig.ram_specs

        c_gen, c_speed, c_cas = c_sig.ram_specs

        if t_gen and c_gen and t_gen != c_gen:

            return 0.0, False

        if t_speed and c_speed and t_speed != c_speed:

            return 0.0, False

        if t_cas and c_cas and t_cas != c_cas:

            return 0.0, False



    # 8. Invariant: Motherboard Chipset (B650 != B650E, X670 != X670E, Z790 != B760)

    if t_sig.motherboard_chipset and c_sig.motherboard_chipset:

        if t_sig.motherboard_chipset != c_sig.motherboard_chipset:

            return 0.0, False



    # 9. Invariant: Display Technology (OLED != QLED != Mini-LED != IPS)

    if t_sig.display_tech and c_sig.display_tech:

        if t_sig.display_tech != c_sig.display_tech:

            return 0.0, False



    # 10. Invariant: TV Series / Model (LG C3 != C4, G3 != G4, C3 != G3)

    if t_sig.tv_model and c_sig.tv_model:

        if t_sig.tv_model != c_sig.tv_model:

            return 0.0, False



    # 11. Invariant: Phone / Sub-model Tier Invariance (Base vs Plus vs Pro vs Pro Max vs Ultra vs 'a' vs FE)

    if t_sig.phone_tier and c_sig.phone_tier:

        if t_sig.phone_tier != c_sig.phone_tier:

            return 0.0, False



    # 12. Invariant: Accessory Segregation

    protective_pattern = r'\b(?:pouch|cover|sleeve|case|skin|strap|stand|holder|protector|film|sticker|decal|cleaner|brush)\s+(?:for|compatible\s+with)\b'

    if re.search(protective_pattern, candidate_title.lower()) and not re.search(protective_pattern, target_title.lower()):

        return 0.0, False



    if not t_sig.is_accessory and c_sig.is_accessory:

        return 0.0, False

    if t_sig.is_accessory and not c_sig.is_accessory and c_sig.console_model:

        return 0.0, False



    # 13. Invariant: Console Hardware Model Mutual Exclusion

    if not t_sig.is_accessory and not c_sig.is_accessory:

        if t_sig.console_model or c_sig.console_model:

            if t_sig.console_model != c_sig.console_model:

                return 0.0, False

    elif t_sig.is_accessory and c_sig.is_accessory:

        if t_sig.console_model and c_sig.console_model:

            t_fam = t_sig.console_model.split("_")[0]

            c_fam = c_sig.console_model.split("_")[0]

            if t_fam != c_fam:

                return 0.0, False



    # 14. Invariant: GPU Number & Suffix Invariance

    if t_sig.gpu_model or c_sig.gpu_model:

        if t_sig.gpu_model != c_sig.gpu_model:

            return 0.0, False

        if t_sig.gpu_suffix != c_sig.gpu_suffix:

            return 0.0, False



    # 14b. Invariant: two different board lines of one GPU (MSI Shadow vs Ventus, ASUS Dual vs Prime vs TUF) are different products with different photos and prices
    if t_sig.gpu_model and c_sig.gpu_model:
        t_line, c_line = _gpu_board_lines(target_title), _gpu_board_lines(candidate_title)
        if t_line and c_line and not (t_line & c_line):
            return 0.0, False

    # 15. Invariant: VRAM Memory Size Invariance

    if t_sig.vram_gb and c_sig.vram_gb:

        if t_sig.vram_gb != c_sig.vram_gb:

            return 0.0, False



    # 16. Invariant: Model Code & Series Invariance (WH-1000XM5 != WH-CH720N, QC45 != QC35)

    if t_sig.model_codes and c_sig.model_codes:

        has_overlap = False

        for t_c in t_sig.model_codes:

            for c_c in c_sig.model_codes:

                if t_c == c_c:

                    has_overlap = True

                    break

                clean_tc = re.sub(r'^(?:wh|wf|ch|xb|qc|rtx|gtx|rx)', '', t_c)

                clean_cc = re.sub(r'^(?:wh|wf|ch|xb|qc|rtx|gtx|rx)', '', c_c)

                if clean_tc and clean_cc and clean_tc == clean_cc:

                    has_overlap = True

                    break

            if has_overlap:

                break

        if not has_overlap:

            return 0.0, False



    # 13. Invariant: Size Mutual Exclusion (Footwear / Apparel Sizing: Size 10 != Size 11)

    if t_sig.size and c_sig.size:

        if t_sig.size != c_sig.size:

            return 0.0, False



    # 14. Invariant: Brand Ecosystem Compatibility

    if not are_brands_compatible(t_sig, c_sig):

        return 0.0, False



    # 14. Multi-Metric Token Similarity & Containment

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



    # Invariant Penalty: If target specifies explicit storage/RAM/size capacity but candidate omits spec entirely, cap score to 0.70

    has_omitted_spec = bool(

        (t_sig.storage_gb and not c_sig.storage_gb) or

        (t_sig.ram_gb and not c_sig.ram_gb) or

        (t_sig.size and not c_sig.size)

    )

    if has_omitted_spec:

        score = min(0.70, score)



    is_valid = score >= 0.35



    return score, is_valid

