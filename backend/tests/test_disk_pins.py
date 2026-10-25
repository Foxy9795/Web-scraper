"""scripts/disk_pins.py vets product addresses already on disk (offline): tracking stripped, own host and market only, real product pages only."""
import importlib.util
import json
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def dp():
    import sys
    sys.path.insert(0, str(BACKEND / "scripts"))
    spec = importlib.util.spec_from_file_location("disk_pins", BACKEND / "scripts" / "disk_pins.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tracking_parameters_are_stripped_and_variant_parameters_kept(dp):
    assert dp.clean_url("https://www.shop.example.com/p/linen-shirt-123456?srsltid=AfmBOo&utm_source=x&gclid=1#reviews") == "https://www.shop.example.com/p/linen-shirt-123456"
    assert dp.clean_url("https://www.shop.example.com/p/shirt-1234?variant=99&emid=abc&color=navy") == "https://www.shop.example.com/p/shirt-1234?variant=99&color=navy"
    assert dp.clean_url("https://www.mercadolibre.com.mx/x/p/MLM1?matt_tool=282381&pdp_filters=a") == "https://www.mercadolibre.com.mx/x/p/MLM1"


@pytest.mark.parametrize("url,domain,why", [
    ("https://www.cyberport.de/apple/pdp/pg01-014/digitaler-cyberport-geschenkgutschein-25-euro.html", "cyberport.de", "gift card"),
    ("https://www.adorama.com/l/Audio/Audio-Bags-and-Cases", "adorama.com", "locator"),
    ("https://www.adorama.com/", "adorama.com", "home"),
    ("https://eg.jumia.com/some-product-name-with-many-words-1234567.html", "jumia.com", "sub-site"),
    ("https://japan.mango.com/commodity/SPUN0477D/MA1658EW23356/", "mango.com", "sub-site"),
    ("https://www.petflow.com/cdn-cgi/challenge-platform/h/b/flow/ov1/392938006", "petflow.com", "locator"),
    ("https://www.petflow.com/dog-food-dry-food?f%5B%5D=brand%3Ahalo&sort=title&type=list", "petflow.com", "filtered"),
    ("https://www.sallybeauty.com/%26SubId1=13929%26level=1%26srcref=https:/x.com/index.php", "sallybeauty.com", "tracking redirect"),
    ("https://www.mediamarkt.es/es/product/360", "mediamarkt.es", "short number"),
    ("https://www.centrecom.com.au/onlineinvoices/digital/27a455f9-7699-42d6-bd2b-5da2b47da918", "centrecom.com.au", "locator"),
    ("https://www.other-store.com/p/linen-shirt-123456", "backcountry.com", "another host"),
])
def test_non_product_and_foreign_addresses_are_dropped(dp, url, domain, why):
    assert dp.drop_reason(url, domain), (url, why)


@pytest.mark.parametrize("url,domain", [
    ("https://www.backcountry.com/zamberlan-aspen-gtx-rr-backpacking-boot-mens", "backcountry.com"),
    ("https://www.coolblue.nl/product/935827/yamaha-ats-b300a-zwart.html", "coolblue.nl"),
    ("https://www.cyberport.de/notebook-und-tablet/notebooks/acer/pdp/1c26-ct7/acer-aspire-16-ai-oled-a16-61m-r583-16-wuxga-oled-ryzen-ai-7-350-32gb-1tb-win11.html", "cyberport.de"),
    ("https://www.flightclub.com/st-runner-essential-new-navy-383055-04", "flightclub.com"),
    ("https://www.overclockers.co.uk/b-grade-evga-geforce-gtx-1070-hybrid-gaming-8192mb-gddr5-pci-express-graphics-card-bg-12y-ea.html", "overclockers.co.uk"),
    ("https://www.centrecom.com.au/asus-rog-strix-xg27acdms-27-qd-oled-qhd-gaming-monitor", "centrecom.com.au"),
    ("https://rh.com/us/en/catalog/product/product.jsp/prod32202183", "rh.com"),
])
def test_real_product_addresses_survive(dp, url, domain):
    assert dp.drop_reason(url, domain) is None


def test_vet_picks_only_untried_failing_store_addresses_and_never_touches_the_pins_file(dp, monkeypatch, tmp_path):
    cov = tmp_path / "cov"
    (cov / "triage").mkdir(parents=True)
    pins_file = cov / "pinned_pages.json"
    pins = {"backcountry.com": ["https://www.backcountry.com/already-tried-boot-mens"]}
    pins_file.write_text(json.dumps(pins), encoding="utf-8")
    (cov / "archive_candidates.json").write_text(json.dumps({
        "backcountry.com": ["https://www.backcountry.com/already-tried-boot-mens?srsltid=zzz", "https://www.backcountry.com/zamberlan-aspen-gtx-rr-backpacking-boot-mens?srsltid=abc",
                            "https://www.backcountry.com/", "https://www.backcountry.com/gift-cards/e-gift"],
        "fine-store.com": ["https://www.fine-store.com/p/some-product-name-123456"],
    }), encoding="utf-8")
    monkeypatch.setattr(dp, "COV", cov)
    monkeypatch.setattr(dp, "failing_stores", lambda: [{"domain": "backcountry.com", "name": "Backcountry"}])
    monkeypatch.setattr(dp, "attempted_urls", lambda: {dp.clean_url(u) for u in pins["backcountry.com"]})
    chosen, report = dp.vet(per_store=3)
    assert chosen == {"backcountry.com": ["https://www.backcountry.com/zamberlan-aspen-gtx-rr-backpacking-boot-mens"]}        # tracking stripped, tried page and home/gift card dropped, working store ignored
    reasons = {why for _, why in report["backcountry.com"]["dropped"]}
    assert any("already tried" in r for r in reasons) and "home page" in reasons
    assert json.loads(pins_file.read_text(encoding="utf-8")) == pins
