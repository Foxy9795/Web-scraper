"""Store-specific product-URL shapes found while measuring coverage."""
import pytest

from app.services.store_registry import is_genuine_product_pdp_url


@pytest.mark.parametrize("url,expected", [
    ("https://www.gap.com/browse/product.do?pid=874301002", True),
    ("https://www.gap.com/browse/category.do?cid=1137372", False),
    ("https://oldnavy.gap.com/browse/product.do?pid=123456022", True),
    ("https://www.zara.com/us/en/linen-blend-shirt-p04043404.html", True),
    ("https://www.zara.com/ad/es/mujer-nuevo-l1180.html", False),
    ("https://www.walmart.com/ip/Some-Product/45516494", True),
    ("https://www.target.com/s/1+gallon+mason+jars", False),
])
def test_store_url_shapes(url, expected):
    assert is_genuine_product_pdp_url(url) is expected


@pytest.mark.parametrize("url,expected", [
    ("https://www.tatacliq.com/reebok-online/reebok-black-sports-shoes", False),
    ("https://www.tatacliq.com/reebok-men-black-running-shoes/p-mp000000017565221", True),
    ("https://www.croma.com/zeb-store/b/sg-manufacturerdetails-modelseries_zeb-rainbow", False),
    ("https://www.croma.com/apple-iphone-16-128gb-black-/p/309676", True),
    ("https://www.ajio.com/levis-men-slim-fit-jeans/p/469583221_blue", True),
    ("https://www.ajio.com/men-jeans/c/830216013", False),
    ("https://www.ikea.com/us/en/p/billy-bookcase-white-00263850/", True),
    ("https://www.ikea.com/us/en/cat/bookcases-10382/", False),
    ("https://www.costco.com/kirkland-signature-coffee.product.100522458.html", True),
    ("https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111", True),
    ("https://www.nike.com/w/mens-shoes-nik1zy7ok", False),
    ("https://www.asos.com/asos-design/asos-design-oversized-t-shirt/prd/204593383", True),
    ("https://www.dell.com/en-in/shop/laptop-computers/spd/dellprorugged14rb14250", True),
    ("https://www.dell.com/en-in/shop/laptops/ar/8605", False),
    ("https://www.etsy.com/listing/123456789/handmade-mug", True),
    ("https://www.lowes.com/pd/DEWALT-20V-Drill/1000387235", True),
    ("https://www.lowes.com/c/Power-tools-Tools", False),
])
def test_store_pdp_rule_table(url, expected):
    assert is_genuine_product_pdp_url(url) is expected


@pytest.mark.parametrize("url,expected", [
    ("https://www.shoppersstop.com/fragrance/c-2082", False),
    ("https://www.shoppersstop.com/calvin-klein-men-eau-de-toilette/p-206612345", True),
    ("https://ustraa.com/1800 103 6121", False),
    ("https://in.puma.com/in/en/pd/softride-pro-running-shoes/377045", True),
    ("https://in.puma.com/in/en/fathers-day/fathers-day-dadtype/fathers-day-dadtype-first-run", False),
    ("https://www.lifestylestores.com/in/en/ginger-women-solid-top/p/1000012345678", True),
])
def test_more_store_shapes(url, expected):
    assert is_genuine_product_pdp_url(url) is expected


@pytest.mark.parametrize("url,expected", [
    ("https://www.zalando.de/tommy-hilfiger-hemd-white-to122d0ml-a11.html", True),
    ("https://www.zalando.de/get-the-look-men/", False),
    ("https://www.liverpool.com.mx/tienda/pdp/playera-tees-manga-corta-para-hombre/12005311", True),
    ("https://www.liverpool.com.mx/tienda/viajes/cat5280345", False),
    ("https://www.sodimac.cl/sodimac-cl/product/110311/taladro-percutor/110311", True),
    ("https://www.sodimac.cl/sodimac-cl/lista/cat6930002/Deportes-y-aire-libre", False),
    ("https://item.rakuten.co.jp/someshop/item-123/", True),
    ("https://brandavenue.rakuten.co.jp/contents/rfmag/202609/", False),
    ("https://jp.mercari.com/item/m12345678901", True),
])
def test_world_store_shapes(url, expected):
    assert is_genuine_product_pdp_url(url) is expected


@pytest.mark.parametrize("url,expected", [
    ("https://www.patagonia.com/product/mens-better-sweater-fleece-jacket/25528.html", True),
    ("https://www.patagonia.com/actionworks/take-action/our-public-lands-are-not-for-sale/", False),
    ("https://www.apple.com/in/shop/buy-watch/apple-watch", True),
    ("https://www.apple.com/ae-ar/app-store/developing-for-the-app-store/", False),
    ("https://www.harborfreight.com/20v-cordless-drill-63465.html", True),
    ("https://www.harborfreight.com/power-tools/power-saws/band-saws-scroll-saws.html", False),
    ("https://www.walgreens.com/locator/walgreens-11103+military+dr", False),
    ("https://www.barnesandnoble.com/w/the-housemaid-freida-mcfadden/1141310436", True),
    ("https://barnesandnoble.com/products/2940196703072", False),
    ("https://www.americanas.com.br/produto/7357298", True),
    ("https://tiki.vn/dien-gia-dung/c1882", False),
    ("https://item.jd.com/100012043978.html", True),
])
def test_more_us_world_shapes(url, expected):
    assert is_genuine_product_pdp_url(url) is expected
