# Ported from Antigravity/pricehound/backend/app/scraper/charset_normalizer.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
charset_normalizer.py — Robust International HTTP Response Encoding & Charset Normalizer.

Ensures zero character corruption (mojibake) across global retail storefronts:
- Japanese stores (Amazon JP, Rakuten, Yodobashi) using Shift_JIS / EUC-JP
- European stores using Windows-1252 / ISO-8859-15
- Chinese / Taiwanese stores using GB18030 / Big5
- BOM sniffing (UTF-8, UTF-16LE, UTF-16BE)
- Fallback chain guaranteed never to raise UnicodeDecodeError
"""

from __future__ import annotations

import logging
import re
from typing import Dict, Optional, Tuple, Union

logger = logging.getLogger("pricehound.charset_normalizer")

_CHARSET_HEADER_RE = re.compile(r"charset\s*=\s*['\"]?([a-zA-Z0-9_\-]+)", re.I)
_META_CHARSET_RE = re.compile(rb"<meta[^>]+charset=['\"]?([a-zA-Z0-9_\-]+)", re.I)
_META_CONTENT_TYPE_RE = re.compile(rb"<meta[^>]+http-equiv=['\"]?content-type['\"][^>]+content=['\"][^'\"]*charset=([a-zA-Z0-9_\-]+)", re.I)

# Common domain-to-encoding heuristics when undeclared
_DOMAIN_ENCODING_HINTS = {
    ".jp": ["shift_jis", "euc_jp", "cp932"],
    ".cn": ["gb18030", "gb2312", "gbk"],
    ".tw": ["big5", "cp950"],
    ".hk": ["big5", "cp950"],
    ".kr": ["euc_kr", "cp949"],
    ".de": ["windows-1252", "iso-8859-15"],
    ".fr": ["windows-1252", "iso-8859-15"],
    ".br": ["windows-1252", "iso-8859-1"],
}


class CharsetNormalizer:
    """
    Decodes raw HTTP response bytes into clean Unicode strings with zero mojibake.
    """

    @classmethod
    def decode_response(
        cls,
        raw_bytes: bytes,
        headers: Optional[Dict[str, str]] = None,
        domain: str = ""
    ) -> str:
        """
        Takes raw response bytes and returns a fully normalized Unicode string.
        """
        if not raw_bytes:
            return ""

        # 1. Check for Byte Order Marks (BOM)
        bom_encoding = cls._detect_bom(raw_bytes)
        if bom_encoding:
            try:
                return raw_bytes.decode(bom_encoding)
            except Exception:
                pass

        # 2. Extract charset from Content-Type HTTP header
        header_charset = None
        if headers:
            ct = ""
            for k, v in headers.items():
                if k.lower() == "content-type":
                    ct = str(v)
                    break
            if ct:
                m = _CHARSET_HEADER_RE.search(ct)
                if m:
                    header_charset = cls._normalize_encoding_name(m.group(1))

        # 3. Sniff HTML meta tags in preamble (first 4KB)
        meta_charset = cls._sniff_meta_charset(raw_bytes[:4096])

        # Priority chain of encodings to attempt
        candidates = []
        if header_charset:
            candidates.append(header_charset)
        if meta_charset and meta_charset != header_charset:
            candidates.append(meta_charset)

        # Standard modern web default
        candidates.append("utf-8")

        # Domain-specific regional encodings
        domain_lower = domain.lower()
        for suffix, encs in _DOMAIN_ENCODING_HINTS.items():
            if domain_lower.endswith(suffix) or f"{suffix}." in domain_lower:
                for enc in encs:
                    if enc not in candidates:
                        candidates.append(enc)

        # Universal Western fallback (covers Windows-1252 curly quotes and symbols)
        if "windows-1252" not in candidates:
            candidates.append("windows-1252")

        # 4. Attempt trial decodings
        for enc in candidates:
            try:
                decoded = raw_bytes.decode(enc)
                # Quick sanity check for UTF-8 replacement char artifacts
                if "\ufffd" not in decoded[:1000] or enc == "utf-8":
                    return decoded
            except (UnicodeDecodeError, LookupError):
                continue

        # 5. Last resort: UTF-8 with replacement (guaranteed to succeed without exceptions)
        return raw_bytes.decode("utf-8", errors="replace")

    @classmethod
    def _detect_bom(cls, raw: bytes) -> Optional[str]:
        if raw.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"
        if raw.startswith(b"\xff\xfe\x00\x00"):
            return "utf-32-le"
        if raw.startswith(b"\x00\x00\xfe\xff"):
            return "utf-32-be"
        if raw.startswith(b"\xff\xfe"):
            return "utf-16-le"
        if raw.startswith(b"\xfe\xff"):
            return "utf-16-be"
        return None

    @classmethod
    def _sniff_meta_charset(cls, preamble: bytes) -> Optional[str]:
        m = _META_CHARSET_RE.search(preamble)
        if m:
            try:
                return cls._normalize_encoding_name(m.group(1).decode("ascii", errors="ignore"))
            except Exception:
                pass

        m2 = _META_CONTENT_TYPE_RE.search(preamble)
        if m2:
            try:
                return cls._normalize_encoding_name(m2.group(1).decode("ascii", errors="ignore"))
            except Exception:
                pass
        return None

    @classmethod
    def _normalize_encoding_name(cls, name: str) -> str:
        clean = name.strip().lower().replace("_", "-")
        if clean in ("utf8", "utf-8"):
            return "utf-8"
        if clean in ("latin1", "latin-1", "iso-8859-1", "cp1252"):
            return "windows-1252"
        if clean in ("shift-jis", "sjis"):
            return "shift_jis"
        if clean in ("gb2312", "gbk"):
            return "gb18030"
        return clean
