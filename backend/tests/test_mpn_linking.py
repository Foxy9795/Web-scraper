"""Pages of one product read on different stores are linked by manufacturer part number (never by marketing title alone); different part numbers or
brands are never merged."""
import pytest
from sqlalchemy import select

from app.models.product import Product
from app.services.matching import resolve_or_create_product
from app.services.product_identity import infer_category_and_brand, mpn_in_title, normalize_mpn

MSI_A = "MSI GeForce RTX 5060 Ti 16G VENTUS 2X OC PLUS Graphics Card - 16GB GDDR7 128-bit 28Gbps PCIe 5.0 x8 HDMI 2.1 DisplayPort 2.1"
MSI_B = "MSI GeForce RTX 5060 Ti 16GB VENTUS 2X PLUS OC Video Card (PCIe 5.0, 8-pin)"


def test_normalize_mpn_accepts_part_numbers_and_rejects_ids_and_barcodes():
    assert normalize_mpn("dual-rtx5060ti-16g") == "DUALRTX5060TI16G"
    assert normalize_mpn("4006381333931") is None       # a barcode
    assert normalize_mpn("12345678") is None            # a store's numeric id
    assert normalize_mpn("X1") is None                  # too short to identify anything
    assert mpn_in_title("DUALRTX5060TI16G", "ASUS DUAL-RTX5060TI-16G Graphics Card")


def test_category_keywords_match_whole_words_only():
    assert infer_category_and_brand("Acer Aspire 5 Slim Laptop")[0] == "Computers"
    assert infer_category_and_brand("Hoka Crew Socks 3-Pack")[0] == "Apparel"      # socks are apparel; "ac" inside "3-Pack" is not an air conditioner
    assert infer_category_and_brand("Daikin 1.5 Ton Split AC")[0] == "Appliances"


@pytest.mark.asyncio
async def test_same_brand_and_part_number_links_two_stores_despite_spec_noise(db_session):
    first, _ = await resolve_or_create_product(db_session, MSI_A, category="Computers", brand="MSI", mpn="RTX 5060 TI 16G VENTUS 2X OC PLUS")
    second, score = await resolve_or_create_product(db_session, MSI_B, category="Electronics", brand="MSI", mpn="RTX-5060-TI-16G-VENTUS-2X-OC-PLUS")
    assert second.id == first.id and score >= 0.97


@pytest.mark.asyncio
async def test_a_page_without_structured_data_links_through_the_part_number_in_its_title(db_session):
    first, _ = await resolve_or_create_product(db_session, "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7", category="Computers", brand="Asus", mpn="DUAL-RTX5060TI-16G")
    second, _ = await resolve_or_create_product(db_session, "ASUS DUAL-RTX5060TI-16G Graphics Card PCIe 5.0 x8", category="General", brand="Asus")
    assert second.id == first.id


@pytest.mark.asyncio
async def test_different_part_numbers_stay_separate_even_with_near_identical_titles(db_session):
    a, _ = await resolve_or_create_product(db_session, "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 Graphics Card", category="Computers", brand="Asus", mpn="DUAL-RTX5060TI-16G")
    b, _ = await resolve_or_create_product(db_session, "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 Graphics Card", category="Computers", brand="Asus", mpn="DUAL-RTX5060TI-O16G")
    assert a.id != b.id


@pytest.mark.asyncio
async def test_the_same_part_number_under_another_brand_is_not_merged(db_session):
    a, _ = await resolve_or_create_product(db_session, "Brand A Widget Pro", category="General", brand="Asus", mpn="WIDGET-PRO-1234")
    b, _ = await resolve_or_create_product(db_session, "Brand B Widget Pro", category="General", brand="Acer", mpn="WIDGET-PRO-1234")
    assert a.id != b.id
    assert len((await db_session.execute(select(Product))).scalars().all()) == 2


def test_one_photo_at_two_qualities_or_sizes_is_one_image():
    import app.scraper  # noqa: F401  (import order: the scraper package must load before image_resolver)
    from app.services.image_resolver import dedupe_images, image_identity_key
    flip_a = "https://rukminim2.flixcart.com/image/832/832/xif0q/computer/abc123/p-image.jpeg?q=60"
    flip_b = "https://rukminim2.flixcart.com/image/832/832/xif0q/computer/abc123/p-image.jpeg?q=80"
    assert image_identity_key(flip_a) == image_identity_key(flip_b)
    assert dedupe_images([flip_a, flip_b]) == [flip_b]                           # the better-quality twin is kept
    amazon_big = "https://m.media-amazon.com/images/I/71abc._AC_SL1500_.jpg"
    amazon_thumb = "https://m.media-amazon.com/images/I/71abc._AC_US40_.jpg"
    assert dedupe_images([amazon_thumb, amazon_big]) == [amazon_big]
    assert image_identity_key("https://x.com/a.jpg") != image_identity_key("https://x.com/b.jpg")     # different pictures stay different


def test_newegg_photos_are_reordered_never_invented():
    import app.scraper  # noqa: F401
    from app.services.image_resolver import expand_and_prioritize_images
    shown = ["https://c1.neweggimages.com/productimage/nb640/14-126-798-01.jpg", "https://c1.neweggimages.com/productimage/nb640/14-126-798-02.jpg"]
    assert expand_and_prioritize_images(shown) == [shown[1], shown[0]]           # front shot first; no -03/-04 addresses made up
