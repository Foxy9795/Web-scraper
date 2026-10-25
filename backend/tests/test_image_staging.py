import asyncio
import io

import pytest
from PIL import Image, ImageDraw

from app.services import image_staging as st


def _photo(bg=(255, 255, 255), size=(400, 300)):
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    d.rectangle([120, 80, 280, 220], fill=(200, 30, 30))
    d.rectangle([180, 130, 220, 170], fill=(255, 255, 255))  # white detail inside the product must survive
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_cutout_removes_outer_white_keeps_inner_white():
    out, method = st.cut_out(Image.open(io.BytesIO(_photo())))
    assert method == "cutout" and out is not None
    a = out.getchannel("A")
    assert a.getpixel((0, 0)) < 20                       # outer corner transparent
    assert a.getpixel((out.width // 2, out.height // 2)) == 255   # white inner patch kept
    assert out.width < 400 and out.height < 300           # cropped to the product


def test_stage_bytes_is_webp_on_theme_background():
    data, method = st.stage_image_bytes(_photo(), "midnight-dark", 320)
    assert method == "cutout"
    img = Image.open(io.BytesIO(data))
    assert img.format == "WEBP" and img.size == (320, 320)
    r, g, b = img.getpixel((2, 2))
    assert max(r, g, b) < 40                              # dark theme background, no white halo


def test_white_product_on_white_falls_back_to_plate():
    im = Image.new("RGB", (300, 300), (255, 255, 255))
    ImageDraw.Draw(im).rectangle([60, 60, 240, 240], fill=(250, 250, 250))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    data, method = st.stage_image_bytes(buf.getvalue(), "midnight-dark", 256)
    assert method.startswith("plate:")
    assert Image.open(io.BytesIO(data)).size == (256, 256)


def test_dark_backdrop_photo_uses_plate():
    data, method = st.stage_image_bytes(_photo(bg=(30, 30, 40)), "pure-light", 256)
    assert method == "plate:no-light-backdrop"


def test_theme_and_size_are_sanitised():
    assert st.normalize_theme("../../etc") == st.DEFAULT_THEME
    assert st.normalize_theme("pure-light") == "pure-light"
    assert st.clamp_size(99999) == st.MAX_SIZE and st.clamp_size(1) == st.MIN_SIZE and st.clamp_size(None) == st.DEFAULT_SIZE


def test_cache_path_prefers_archive_folder(tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    (tmp_path / "products" / "7-some-kettle").mkdir(parents=True)
    p = st.staged_path("https://x.com/a.jpg", 7, "midnight-dark", 640)
    assert p.parent == tmp_path / "products" / "7-some-kettle" / "images" / "staged"
    q = st.staged_path("https://x.com/a.jpg", 8, "midnight-dark", 640)
    assert q.parent == tmp_path / "image_staging" / "8"       # archive folder is never created here
    assert not (tmp_path / "products" / "8-product").exists()


@pytest.mark.asyncio
async def test_background_job_does_not_block_and_writes_file(tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    raw = _photo()
    gate = asyncio.Event()

    async def fetch(url):
        await gate.wait()
        return raw, "image/png"

    path = st.staged_path("https://x.com/b.jpg", None, "midnight-dark", 256)
    assert st.ensure_staged_async("https://x.com/b.jpg", None, "midnight-dark", 256, fetch) == "pending"   # returns at once
    assert st.ensure_staged_async("https://x.com/b.jpg", None, "midnight-dark", 256, fetch) == "pending"   # deduplicated
    assert not path.exists()
    gate.set()
    for _ in range(100):
        if st.status_of(path) == "ready":
            break
        await asyncio.sleep(0.05)
    assert st.status_of(path) == "ready"
    assert Image.open(path).size == (256, 256)


@pytest.mark.asyncio
async def test_failed_job_is_remembered(tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    async def fetch(url):
        raise RuntimeError("boom")

    path = st.staged_path("https://x.com/c.jpg", None, "midnight-dark", 256)
    st.ensure_staged_async("https://x.com/c.jpg", None, "midnight-dark", 256, fetch)
    for _ in range(100):
        if st.status_of(path) == "failed":
            break
        await asyncio.sleep(0.05)
    assert st.status_of(path) == "failed"
    assert st.ensure_staged_async("https://x.com/c.jpg", None, "midnight-dark", 256, fetch) == "failed"   # no retry storm
