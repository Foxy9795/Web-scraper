"""Amazon product galleries: read from the page's own `colorImages.initial` block (selected variant only)."""
import json

from app.services.image_resolver import extract_amazon_gallery, is_amazon_host, merge_gallery

BASE = "https://m.media-amazon.com/images/I/"


def _page(items, quote="'"):
    block = json.dumps(items)
    return f"<script>var data = {{ {quote}colorImages{quote}: {{ {quote}initial{quote}: {block} }}, 'colorToAsin': {{}} }};</script>"


def test_gallery_uses_hires_then_large_in_page_order_and_strips_size_modifiers():
    html = _page([
        {"hiRes": BASE + "AAA111._AC_SL1500_.jpg", "large": BASE + "AAA111._AC_SL1000_.jpg"},
        {"hiRes": None, "large": BASE + "BBB222._AC_SX679_.jpg"},
        {"hiRes": BASE + "AAA111._AC_SL1500_.jpg"},   # duplicate
        {"hiRes": BASE + "CCC333._AC_SL1500_.jpg"},
    ])
    assert extract_amazon_gallery(html) == [BASE + "AAA111.jpg", BASE + "BBB222.jpg", BASE + "CCC333.jpg"]


def test_gallery_accepts_double_quoted_json_keys():
    html = _page([{"hiRes": BASE + "ZZZ999._AC_SL1500_.jpg"}], quote='"')
    assert extract_amazon_gallery(html) == [BASE + "ZZZ999.jpg"]


def test_gallery_inside_parsejson_string_as_amazon_ca_and_mx_serve_it():
    block = json.dumps([{"hiRes": BASE + "AAA111._AC_SL1500_.jpg"}, {"hiRes": BASE + "BBB222._AC_SL1500_.jpg", "thumb": "it's"}]).replace("'", chr(92) + "'")
    html = "<script>data = { 'colorImages': { 'initial': A.$.parseJSON('" + block + "') }, 'x': 1 };</script>"
    assert extract_amazon_gallery(html) == [BASE + "AAA111.jpg", BASE + "BBB222.jpg"]


def test_other_variants_are_not_read():
    html = _page([{"hiRes": BASE + "MINE01._AC_SL1500_.jpg"}]) + f'<script>{{"colorImages": {{"initial": [{{"hiRes": "{BASE}OTHER1.jpg"}}]}}}}</script>'
    assert extract_amazon_gallery(html) == [BASE + "MINE01.jpg"]   # first block only; other colours' images are never mixed in


def test_no_block_or_garbage_gives_empty_list():
    assert extract_amazon_gallery("<html>nothing</html>") == []
    assert extract_amazon_gallery("'colorImages': { 'initial': [ {broken") == []
    assert extract_amazon_gallery(None) == []


def test_merge_keeps_main_first_and_never_duplicates():
    gallery = [BASE + "AAA111.jpg", BASE + "BBB222.jpg"]
    merged = merge_gallery(BASE + "AAA111._SX300_.jpg", [BASE + "CCC333.jpg"], gallery)
    assert merged == [BASE + "AAA111.jpg", BASE + "BBB222.jpg", BASE + "CCC333.jpg"]
    assert merge_gallery("x", ["a"], []) == ["a"]   # no gallery: nothing changes


def test_amazon_host_detection():
    for url in ("https://www.amazon.in/dp/B0", "https://amazon.com.au/dp/B0", "https://smile.amazon.co.uk/x", "https://www.amazon.sg/dp/B0"):
        assert is_amazon_host(url)
    for url in ("https://notamazon.com/x", "https://amazon.evil.com/x", "https://example.com/amazon.in"):
        assert not is_amazon_host(url)


def test_marketing_infographics_are_dropped_when_real_shots_remain():
    from app.services.image_resolver import drop_infographics
    kept = drop_infographics(["https://x/a/xbox-front.jpg", "https://x/a/pick-your-perfect-xbox-console.jpg", "https://x/images/S/aplus-media/1.jpg", "https://x/a/tvs-side.jpg"])
    assert kept == ["https://x/a/xbox-front.jpg", "https://x/a/tvs-side.jpg"]
    assert drop_infographics(["https://x/a/comparison.jpg"]) == ["https://x/a/comparison.jpg"]      # nothing else to show: kept
