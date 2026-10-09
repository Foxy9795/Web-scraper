import pytest
from app.scraper.newegg_solver import (
    extract_newegg_item_id,
    NeweggSolver,
    newegg_solver
)
from app.scraper.base_parser import ScrapedData


def test_extract_newegg_item_id_standard_urls():
    url1 = "https://www.newegg.com/amd-ryzen-7-7800x3d-ryzen-7-7000-series-raphael-zen-4-socket-am5/p/N82E16819113793"
    assert extract_newegg_item_id(url1) == "N82E16819113793"

    url2 = "https://www.newegg.com/p/N82E16819113793"
    assert extract_newegg_item_id(url2) == "N82E16819113793"

    url3 = "https://www.newegg.com/global/uk-en/p/N82E16819113793?Item=N82E16819113793"
    assert extract_newegg_item_id(url3) == "N82E16819113793"

    url4 = "https://www.newegg.com/p/9SIACCU4S65481"
    assert extract_newegg_item_id(url4) == "9SIACCU4S65481"

    url5 = "https://www.newegg.com/product/api/ProductRealtime?Item=19-113-793"
    assert extract_newegg_item_id(url5) == "19-113-793"


def test_extract_newegg_item_id_invalid():
    assert extract_newegg_item_id("") is None
    assert extract_newegg_item_id("https://www.amazon.com/dp/B0CX23V25D") is None
    assert extract_newegg_item_id("https://www.newegg.com/all-products") is None


def test_newegg_solver_realtime_payload_parsing():
    solver = NeweggSolver()
    mock_payload = {
        "MainItem": {
            "FinalPrice": "338.99",
            "OriginalPrice": "449.00",
            "Instock": True,
            "Description": {
                "Title": "AMD Ryzen 7 7800X3D - Ryzen 7 7000 Series Zen 4 8-Core AM5 Processor - Newegg.com"
            },
            "MainImage": {
                "ImageName": "19-113-793-01.jpg"
            },
            "ItemNumber": "N82E16819113793"
        }
    }

    url = "https://www.newegg.com/p/N82E16819113793"
    res = solver._parse_realtime_payload(mock_payload, url, "N82E16819113793")

    assert res is not None
    assert isinstance(res, ScrapedData)
    assert res.price == 338.99
    assert res.original_price == 449.00
    assert res.in_stock is True
    assert "AMD Ryzen 7 7800X3D" in res.title
    assert "Newegg.com" not in res.title  # Suffix stripped
    assert res.currency == "USD"
    assert res.store_domain == "newegg.com"
    assert res.winning_selector == "newegg_api:ProductRealtime"
    assert res.resolution_layer == "L1_NEWEGG_REALTIME_API"
    assert res.image_url is not None
    assert "19-113-793-02.jpg" in res.image_url or "19-113-793-01.jpg" in res.image_url


def test_newegg_solver_out_of_stock_payload():
    solver = NeweggSolver()
    mock_payload = {
        "MainItem": {
            "FinalPrice": "99.99",
            "Instock": False,
            "InventoryStatus": "Out of Stock",
            "Title": "AMD Ryzen 5 5600 6-Core Processor",
            "Image": "https://c1.neweggimages.com/ProductImage/19-113-770-01.jpg"
        }
    }

    url = "https://www.newegg.com/p/N82E16819113770"
    res = solver._parse_realtime_payload(mock_payload, url, "N82E16819113770")

    assert res is not None
    assert res.price == 99.99
    assert res.in_stock is False


@pytest.mark.asyncio
async def test_stores_newegg_parser_integration():
    from app.scraper.stores.newegg import NeweggStoreParser
    parser = NeweggStoreParser()
    assert parser.domain == "newegg.com"
    assert hasattr(parser, "solve_async")
