"""Page decoding: international stores must not be garbled, and decoding never raises."""
from app.scraper.html_decoding import decode_html

JA = "価格 1,980円 在庫あり"
ZH = "价格 299元 现货"
EU = "Prix : 49,99 € – café crème"


def _page(text, meta=""):
    return f"<html><head>{meta}</head><body>{text}</body></html>"


def test_shift_jis_declared_only_in_meta():
    raw = _page(JA, '<meta http-equiv="Content-Type" content="text/html; charset=Shift_JIS">').encode("shift_jis")
    assert JA in decode_html(raw, "text/html")


def test_euc_jp_from_the_header():
    raw = _page(JA).encode("euc_jp")
    assert JA in decode_html(raw, "text/html; charset=EUC-JP")


def test_gbk_and_big5():
    assert ZH in decode_html(_page(ZH, '<meta charset="gbk">').encode("gbk"), "text/html")
    assert "價格" in decode_html(_page("價格 NT$299", '<meta charset="big5">').encode("big5"), None)


def test_windows_1252_page():
    assert EU in decode_html(_page(EU, '<meta charset="windows-1252">').encode("cp1252"), "text/html")


def test_utf8_mislabelled_as_latin1_is_still_read_as_utf8():
    raw = _page(EU).encode("utf-8")
    text = decode_html(raw, "text/html; charset=ISO-8859-1")
    assert EU in text and "Ã" not in text


def test_bom_wins():
    assert "café" in decode_html(codecs_bom("café"), "text/html; charset=iso-8859-1")


def codecs_bom(text):
    import codecs
    return codecs.BOM_UTF8 + text.encode("utf-8")


def test_undeclared_legacy_bytes_pick_a_plausible_encoding_and_never_raise():
    raw = _page("Prix : 49,99 € café").encode("cp1252")
    assert "café" in decode_html(raw, None)
    junk = bytes(range(256)) * 3
    assert isinstance(decode_html(junk, None), str)
    assert decode_html(b"", None) == ""


def test_unknown_declared_charset_is_ignored():
    assert "café" in decode_html(_page("café", '<meta charset="no-such-codec">').encode("utf-8"), "text/html; charset=bogus")


def test_plain_ascii_and_utf8_pass_through():
    assert decode_html(b"<html>hello</html>", "text/html") == "<html>hello</html>"
    assert "日本語" in decode_html("日本語".encode("utf-8"), "text/html; charset=utf-8")
