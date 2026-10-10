"""
antibot_detector.py — Enterprise Anti-Bot & WAF Diagnostic Engine.
Inspired by microlinkhq/is-antibot, Scrapfly antibot-detector, and Kaliiiiiiiiii/patchright.

Accurately identifies over 12 modern anti-bot protection providers, their specific challenge
types, and determines optimal cascade escalation routes without full browser execution.
"""

import re
from dataclasses import dataclass
from typing import Optional, Dict, List


@dataclass
class AntiBotDiagnosis:
    is_blocked: bool
    provider: Optional[str] = None          # cloudflare, akamai, datadome, kasada, perimeterx, incapsula, aws_waf, shape, etc.
    technique: Optional[str] = None         # turnstile, js_challenge, pow, sensor, rate_limit, ip_block, captcha
    confidence: float = 0.0                 # 0.0 - 1.0
    recommended_layer: Optional[str] = None # L3D_SIDECAR, L4_CAMOUFOX, L4_PLAYWRIGHT, L3B_STORE_SEARCH
    raw_indicators: Optional[List[str]] = None


# ── SIGNATURE DEFINITIONS ───────────────────────────────────────────────────

CLOUDFLARE_SIGNATURES = [
    (r"challenges\.cloudflare\.com", "turnstile", 0.98),
    (r"cf-chl-bypass", "turnstile", 0.95),
    (r"cf-turnstile", "turnstile", 0.95),
    (r"Just a moment\.\.\.", "turnstile", 0.95),
    (r"Attention Required! \| Cloudflare", "ip_block", 0.95),
    (r"Checking your browser before accessing", "js_challenge", 0.95),
    (r"Cloudflare Ray ID:", "generic_block", 0.85),
    (r"cf-mitigated", "rate_limit", 0.90),
]

AKAMAI_SIGNATURES = [
    (r"/_bm/_data", "sensor", 0.98),
    (r"ak_bmsc", "sensor", 0.95),
    (r"_abck", "sensor", 0.95),
    (r"bm_sz", "sensor", 0.90),
    (r"AkamaiGHost", "generic_block", 0.85),
    (r"Access Denied.*You don't have permission to access", "ip_block", 0.90),
    (r"Reference #\d+\.[0-9a-f]+\.[0-9a-f]+", "ip_block", 0.92),
]

DATADOME_SIGNATURES = [
    (r"geo\.captcha-delivery\.com", "captcha", 0.98),
    (r"datadome\.js", "sensor", 0.95),
    (r"x-datadome", "generic_block", 0.95),
    (r"datadome-client", "sensor", 0.90),
    (r"dd\.js", "sensor", 0.90),
]

KASADA_SIGNATURES = [
    (r"/kpsdk/", "pow", 0.98),
    (r"x-kpsdk-ct", "pow", 0.98),
    (r"x-kpsdk-v", "pow", 0.98),
    (r"x-kpsdk-cd", "pow", 0.98),
    (r"/tl", "pow", 0.90),
    (r"/cd", "pow", 0.90),
]

PERIMETERX_SIGNATURES = [
    (r"captcha\.perimeterx\.net", "captcha", 0.98),
    (r"client\.perimeterx\.net", "sensor", 0.98),
    (r"/_px3", "sensor", 0.95),
    (r"_pxhd", "sensor", 0.90),
    (r"_pxde", "sensor", 0.90),
    (r"px-captcha", "captcha", 0.95),
    (r"humansecurity\.com", "sensor", 0.95),
]

INCAPSULA_SIGNATURES = [
    (r"incapsula\.com", "generic_block", 0.95),
    (r"_incap_ses", "sensor", 0.95),
    (r"visid_incap", "sensor", 0.95),
    (r"_utmvc", "pow", 0.95),
    (r"Request unsuccessful\. Incapsula incident ID", "ip_block", 0.98),
]

AWS_WAF_SIGNATURES = [
    (r"aws-waf-token", "sensor", 0.98),
    (r"awswaf", "sensor", 0.95),
    (r"x-amzn-waf-action", "rate_limit", 0.95),
    (r"AWS WAF", "generic_block", 0.90),
]

SHAPE_SIGNATURES = [
    (r"_imp_apg", "sensor", 0.95),
    (r"f5_cspm", "sensor", 0.95),
    (r"shape_security", "sensor", 0.95),
]


# -- Interstitial walls ----------------------------------------------------------------------------------------------------------------------
# A wall that is a TINY document whose only job is to run a challenge script, wait for a queue or redirect once a token is set. Each shape is recorded
# from a real store page (tests/fixtures/html/challenges/). The marker is only trusted on a document smaller than `max_bytes`: a rich product page may
# embed the same vendor script passively, a challenge page never has product content. (provider, technique, marker, max_bytes)
INTERSTITIAL_WALLS = [
    ("akamai", "interstitial", re.compile(r"/_sec/verify\?provider=interstitial|[?&]bm-verify=", re.I), 12_000),             # zara.com
    ("aws_waf", "interstitial", re.compile(r"AwsWafIntegration\.(?:getToken|forceRefreshToken)", re.I), 20_000),             # zepto
    ("alibaba_punish", "captcha", re.compile(r"/_{5}tmd_{5}/punish|[?&]x5secdata=", re.I), 12_000),                          # lazada.*
    ("client_challenge", "js_challenge", re.compile(r"<title>\s*Client Challenge\s*</title>|/_fs-ch-[\w-]+/", re.I), 12_000),  # hollisterco.com, abercrombie.com, rossmann.de
    ("bot_page_flag", "generic_block", re.compile(r"window\.isBotPage\s*=\s*true", re.I), 30_000),                          # mytheresa.com
    ("baleen", "js_challenge", re.compile(r"__blnChallengeStore|visit_baleen_", re.I), 30_000),                             # cdiscount.com
    ("queue_failover", "queue", re.compile(r"<title>\s*Hang Tight!\s*Routing to checkout", re.I), 30_000),                   # patagonia.com
]
# F5 / Shape: the whole document is one obfuscated script. Only a page with NO visible text is the challenge (the same script also guards real pages).
_SHAPE_SHELL_MARKER = re.compile(r"window\[['\"]istlWasHere['\"]\]\s*=")
_SCRIPT_OR_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def interstitial_wall(html: str) -> Optional[Dict[str, str]]:
    """{provider, technique} when the document is one of the known interstitial walls, else None."""
    if not html:
        return None
    size = len(html)
    for provider, technique, marker, max_bytes in INTERSTITIAL_WALLS:
        if size <= max_bytes and marker.search(html):
            return {"provider": provider, "technique": technique}
    if _SHAPE_SHELL_MARKER.search(html[:4000]):
        visible = _TAG_RE.sub(" ", _SCRIPT_OR_STYLE_RE.sub(" ", html))
        if len(visible.split()) < 5:
            return {"provider": "shape", "technique": "js_challenge"}
    return None


class AntiBotDetector:
    """
    Analyzes HTTP headers, status codes, cookies, and response bodies
    to identify active anti-bot systems.
    """

    def diagnose(
        self,
        html: str,
        status_code: int = 200,
        headers: Optional[Dict[str, str]] = None,
        cookies: Optional[Dict[str, str]] = None
    ) -> AntiBotDiagnosis:
        headers_dict = {k.lower(): str(v).lower() for k, v in (headers or {}).items()}
        cookies_dict = {k.lower(): str(v).lower() for k, v in (cookies or {}).items()}
        html_str = html or ""

        # 1. Header and Status-Code Checks
        server_header = headers_dict.get("server", "")
        cf_ray = headers_dict.get("cf-ray", "")
        x_datadome = headers_dict.get("x-datadome", "")
        x_kpsdk = any("kpsdk" in k for k in headers_dict)

        # If the page is large (>25KB) and does not have a challenge title, it is a rendered page
        has_challenge_title = any(kw in html_str[:2000].lower() for kw in ["just a moment...", "attention required!", "robot check", "access denied", "security check", "let us know you're not a robot"])

        # 1b. Interstitial walls: a tiny challenge / queue document (recorded real pages), blocked whatever the status code says
        wall = interstitial_wall(html_str)
        if wall:
            return AntiBotDiagnosis(
                is_blocked=True,
                provider=wall["provider"],
                technique=wall["technique"],
                confidence=0.95,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=[f"{wall['provider']}_interstitial"]
            )

        # 2. Check Kasada (PoW)
        if x_kpsdk or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in KASADA_SIGNATURES):
            return AntiBotDiagnosis(
                is_blocked=status_code in (403, 429, 503) or (len(html_str) < 5000 and has_challenge_title),
                provider="kasada",
                technique="pow",
                confidence=0.98,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=["kasada_pow_detected"]
            )

        # 3. Check DataDome
        if x_datadome or "datadome" in cookies_dict or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in DATADOME_SIGNATURES):
            is_blocked = status_code in (403, 429) or ("captcha-delivery" in html_str and len(html_str) < 15000)
            return AntiBotDiagnosis(
                is_blocked=is_blocked,
                provider="datadome",
                technique="captcha" if "captcha" in html_str else "sensor",
                confidence=0.95,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=["datadome_detected"]
            )

        # 4. Check PerimeterX / HUMAN
        if "_px3" in cookies_dict or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in PERIMETERX_SIGNATURES):
            is_blocked = status_code in (403, 429) or (len(html_str) < 20000 and ("px-captcha" in html_str or "Access to this page has been denied" in html_str))
            return AntiBotDiagnosis(
                is_blocked=is_blocked,
                provider="perimeterx",
                technique="captcha" if "px-captcha" in html_str else "sensor",
                confidence=0.95,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=["perimeterx_detected"]
            )

        # 5. Check Cloudflare Turnstile / Challenges
        if cf_ray or "cloudflare" in server_header or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in CLOUDFLARE_SIGNATURES):
            if status_code in (403, 503) or (len(html_str) < 25000 and has_challenge_title):
                return AntiBotDiagnosis(
                    is_blocked=True,
                    provider="cloudflare",
                    technique="turnstile" if "turnstile" in html_str else "generic_block",
                    confidence=0.95,
                    recommended_layer="L4_CAMOUFOX",
                    raw_indicators=["cloudflare_challenge_detected"]
                )

        # 6. Check Akamai Bot Manager
        if "_abck" in cookies_dict or "ak_bmsc" in cookies_dict or "akamai" in server_header or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in AKAMAI_SIGNATURES):
            is_blocked = status_code in (403, 429) or (len(html_str) < 10000 and has_challenge_title)
            return AntiBotDiagnosis(
                is_blocked=is_blocked,
                provider="akamai",
                technique="sensor",
                confidence=0.92,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=["akamai_sensor_detected"]
            )

        # 7. Check Imperva / Incapsula
        if "_incap_ses" in cookies_dict or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in INCAPSULA_SIGNATURES):
            is_blocked = status_code in (403, 503) or "Incapsula incident ID" in html_str
            return AntiBotDiagnosis(
                is_blocked=is_blocked,
                provider="incapsula",
                technique="pow" if "_utmvc" in html_str else "generic_block",
                confidence=0.95,
                recommended_layer="L4_CAMOUFOX",
                raw_indicators=["incapsula_detected"]
            )

        # 8. Check AWS WAF
        if "aws-waf-token" in cookies_dict or any(re.search(sig, html_str, re.IGNORECASE) for sig, _, _ in AWS_WAF_SIGNATURES):
            is_blocked = status_code in (403, 405, 429)
            return AntiBotDiagnosis(
                is_blocked=is_blocked,
                provider="aws_waf",
                technique="sensor",
                confidence=0.92,
                recommended_layer="L3D_SIDECAR",
                raw_indicators=["aws_waf_detected"]
            )

        # 9. Generic Status Code Blocks
        if status_code in (403, 429, 503):
            return AntiBotDiagnosis(
                is_blocked=True,
                provider="generic_waf",
                technique="status_code_rejection",
                confidence=0.80,
                recommended_layer="L3B_STORE_SEARCH",
                raw_indicators=[f"http_status_{status_code}"]
            )

        # 10. Clean Page / Passed
        return AntiBotDiagnosis(
            is_blocked=False,
            provider=None,
            technique=None,
            confidence=1.0,
            recommended_layer=None,
            raw_indicators=[]
        )


antibot_detector = AntiBotDetector()
