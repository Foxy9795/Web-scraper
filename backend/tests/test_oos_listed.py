"""An OUT_OF_STOCK row counts as a working store only when its page is a product page (title matches the product in the address, not a promo / category / error page)."""
import pytest

from app.services.coverage_queue import oos_is_listed, oos_page_is_a_product


@pytest.mark.parametrize("url,title", [
    ("https://www.moosejaw.com/f/camp-hike-new-arrivals", "We're sorry! The site is currently unavailable."),
    ("https://www.nectarsleep.com/p/military-discount", "UP TO 40% OFF FOR MILITARY MEMBERS | Nectar Mattress"),
    ("https://boots.com/no7-skincare/no7-beauty-advent-calendars", "No7 Beauty Advent Calendars"),
    ("https://www.paiinternational.in/ct/washing-machines-and-dryers/", "Buy Online"),
    ("https://www.shopbop.com/clothing/br/v=1/69596.htm?f=colors-Silver", "Designers"),
    ("https://us-store.msi.com/Laptops/Laptop-Accessories/Power-Adapters/957-15431P-101", "MSI STORE"),
    ("https://home.woot.com/plus/toybox-treasures-buy-6-units-get-60-off", "Free shipping for Prime members on Woot!"),
    ("https://www.bedbathandbeyond.com/the-window-shop", "Shop and save on everything you need to elevate your space! Window treatments for every room"),
    ("https://www.dmart.in/product/home-zone-kalash-induction-pressure-cooker", "Buy Groceries, Daily Essentials and Household Items Online"),
])
def test_pages_that_are_not_products_do_not_count(url, title):
    assert oos_page_is_a_product(url, title) is False


@pytest.mark.parametrize("url,title", [
    ("https://www.worldmarket.com/p/indoor-rug-pad-112.html", "Indoor Rug Pad"),
    ("https://www.audio-technica.com/ae4100-le.html", "AE4100/LE"),
    ("https://www.lowes.com/pd/OB-LOFTWORK-12X20/5015635359", "OB LOFTWORK 12X20"),
    ("https://www.amazon.de/dp/B0ABCDEFGH", "Logitech G Astro A50 Lightspeed Kabelloses Gaming-Headset"),
    ("https://www.game.co.za/DIY/Tools-Machinery/Power-Tool-Accessories/p/000000000000661013", "TORK CRAFT 7Pc Screwdriver Bit Set TC02507"),
    ("https://www.jcpenney.com/p/true-fit-womens-lab-grown-white-diamond-10k-gold-eternity-wedding-band/ppr5008804653",
     "True FIT (F / Si2) Womens 3.5MM 5 CT. T.W. Lab Grown White Diamond 10K Gold Eternity Wedding Band"),
])
def test_real_product_pages_still_count(url, title):
    assert oos_page_is_a_product(url, title) is True


def test_a_row_counts_only_through_a_product_page():
    row = {"outcome": "OUT_OF_STOCK", "pages": [{"class": "OUT_OF_STOCK", "out_of_stock": True, "url": "https://www.worldmarket.com/p/indoor-rug-pad-112.html", "title": "Indoor Rug Pad"}]}
    assert oos_is_listed(row) is True
    row["pages"][0].update(url="https://www.moosejaw.com/f/camp-hike-new-arrivals", title="We're sorry! The site is currently unavailable.")
    assert oos_is_listed(row) is False
