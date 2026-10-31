import pytest
from PIL import Image, ImageDraw

from app.services.image_front_pick import front_first, image_metrics, is_text_heavy


def _front():
    im = Image.new("RGB", (300, 300), (240, 120, 20))      # a saturated orange box front
    ImageDraw.Draw(im).rectangle([60, 60, 240, 240], fill=(30, 30, 200))
    return im


def _back():
    im = Image.new("RGB", (300, 300), (40, 40, 40))      # a dark grey card full of fine white text lines
    d = ImageDraw.Draw(im)
    for y in range(20, 290, 6):
        for x in range(20, 280, 14):
            d.rectangle([x, y, x + 9, y + 2], fill=(235, 235, 235))
    return im


def test_back_of_box_is_text_heavy_and_front_is_not():
    assert is_text_heavy(image_metrics(_back())) is True
    assert is_text_heavy(image_metrics(_front())) is False


def test_plain_white_background_product_is_not_text_heavy():
    im = Image.new("RGB", (300, 300), "white")
    ImageDraw.Draw(im).ellipse([90, 90, 210, 210], fill=(200, 30, 30))
    assert is_text_heavy(image_metrics(im)) is False


def test_text_heavy_pictures_move_behind_the_others_stably():
    urls = ["back.jpg", "front1.jpg", "front2.jpg", "specs.jpg", "front3.jpg"]
    flags = {"back.jpg": True, "specs.jpg": True}
    assert front_first(urls, flags) == ["front1.jpg", "front2.jpg", "front3.jpg", "back.jpg", "specs.jpg"]


@pytest.mark.parametrize("flags", [{}, {"a": True, "b": True}])
def test_nothing_moves_when_none_or_all_look_alike(flags):
    assert front_first(["a", "b"], flags) == ["a", "b"]


def _banner():
    im = Image.new("RGB", (300, 300), (8, 28, 70))      # a dark navy tile with a little text and a graphic, like an A+ content banner
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 200, 30], fill=(235, 235, 235))
    d.rectangle([20, 230, 280, 250], fill=(30, 90, 200))
    return im


def test_dark_saturated_marketing_banner_is_not_a_product_photo():
    assert is_text_heavy(image_metrics(_banner())) is True


def test_dark_studio_box_front_is_still_a_product_photo():
    im = Image.new("RGB", (300, 300), (50, 50, 50))      # the CPU box front: dark grey with strong orange parts
    ImageDraw.Draw(im).polygon([(0, 300), (300, 300), (300, 120)], fill=(240, 110, 10))
    ImageDraw.Draw(im).rectangle([80, 80, 220, 220], fill=(230, 160, 40))
    assert is_text_heavy(image_metrics(im)) is False


def test_product_photo_on_white_with_detail_is_not_flagged_as_a_back_card():
    im = Image.new("RGB", (300, 300), (252, 252, 252))      # a grey graphics card with fine detail on white: edge-rich but light, like Amazon's real product photos
    d = ImageDraw.Draw(im)
    d.rectangle([40, 120, 260, 200], fill=(60, 60, 62))
    for x in range(48, 256, 6):
        d.line([x, 124, x, 196], fill=(150, 150, 152), width=1)
    assert is_text_heavy(image_metrics(im)) is False


def _on_white(box):
    im = Image.new("RGB", (300, 300), "white")
    ImageDraw.Draw(im).rectangle(box, fill=(40, 40, 40))
    return im


def test_good_photo_rule_rejects_sliver_side_view_and_full_bleed_banners():
    from app.services.image_front_pick import is_good_photo
    assert is_good_photo(image_metrics(_on_white([30, 70, 270, 230]))) is True          # wide product on white
    assert is_good_photo(image_metrics(_on_white([120, 10, 180, 290]))) is False        # narrow sliver (side view of a card's bracket)
    full = Image.new("RGB", (300, 300), (110, 110, 110))                               # grey full-bleed marketing tile
    assert is_good_photo(image_metrics(full)) is False
