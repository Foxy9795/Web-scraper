"""
Turn fetched page bytes into text without garbling non-UTF-8 stores (Shift_JIS / EUC-JP Japanese shops, GBK / Big5 Chinese shops, Windows-1252 and
ISO-8859-x European shops), and never raise.

Order: byte-order mark; the HTTP header's charset; a <meta charset> in the first 4 KB; valid UTF-8; a plausibility pick among legacy encodings.
One practical correction to the header: servers often label UTF-8 pages "ISO-8859-1", so a Latin-1/ASCII label on bytes that are valid UTF-8 is overridden.
"""
import codecs
import re
from typing import List, Optional

_LATIN_LABELS = {"iso-8859-1", "latin-1", "latin1", "us-ascii", "ascii", "windows-1252", "cp1252", "iso-8859-15"}
_LEGACY_CANDIDATES = ("cp1252", "shift_jis", "euc_jp", "gb18030", "big5", "euc_kr", "cp1251", "cp1250")
_META_RE = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_\-:.]+)""", re.I)
_HEADER_RE = re.compile(r"charset\s*=\s*[\"']?([A-Za-z0-9_\-:.]+)", re.I)


def _known(label: Optional[str]) -> Optional[str]:
    if not label:
        return None
    try:
        return codecs.lookup(label.strip().strip("\"'")).name
    except LookupError:
        return None


def _strict(content: bytes, codec: str) -> Optional[str]:
    try:
        return content.decode(codec)
    except (UnicodeDecodeError, LookupError):
        return None


def _implausibility(text: str) -> int:
    """Higher = more likely a wrong decoding: replacement characters, C1 control codes, and the 'Ã' / 'â€' signatures of UTF-8 read as Latin-1."""
    return text.count("�") * 5 + sum(1 for ch in text if "\x80" <= ch <= "\x9f") * 5 + text.count("Ã") + text.count("â€")


def decode_html(content: bytes, content_type: Optional[str] = None) -> str:
    if not content:
        return ""
    for bom, codec in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")):
        if content.startswith(bom):
            decoded = _strict(content, codec)
            if decoded is not None:
                return decoded

    header = _HEADER_RE.search(content_type or "")
    declared: List[str] = []
    if header:
        declared.append(header.group(1))
    meta = _META_RE.search(content[:4096])
    if meta:
        declared.append(meta.group(1).decode("ascii", "ignore"))

    utf8 = _strict(content, "utf-8")
    for label in declared:
        codec = _known(label)
        if not codec:
            continue
        if codec in ("utf-8",):
            return content.decode("utf-8", "replace")
        if label.lower() in _LATIN_LABELS and utf8 is not None and any(b > 127 for b in content):
            return utf8                                    # labelled Latin-1 but really UTF-8 (a very common server mistake)
        decoded = _strict(content, codec)
        if decoded is not None:
            return decoded

    if utf8 is not None:
        return utf8

    best, best_score = None, None
    for codec in _LEGACY_CANDIDATES:
        decoded = _strict(content, codec)
        if decoded is None:
            continue
        score = _implausibility(decoded)
        if best_score is None or score < best_score:
            best, best_score = decoded, score
    return best if best is not None else content.decode("latin-1", "replace")
