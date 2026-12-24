"""The coverage harness must judge failed pages by the HTML the cascade itself saw (not a weaker re-fetch) and use the shared Chrome identity."""
import asyncio
import sys
from pathlib import Path

import httpx
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diagnose_failures as diag  # noqa: E402
import measure_store_coverage as msc  # noqa: E402


class _FakeCascade:
    def __init__(self, html):
        self._html = html

    async def scrape(self, url):
        from app.scraper.cascade import note_seen_page
        await asyncio.sleep(0)
        note_seen_page(self._html, rendered=True)     # what the cascade's own layers saw
        return None, "FAILED"


@pytest.mark.asyncio
async def test_a_failed_pages_html_is_saved_and_found_by_the_diagnosis(tmp_path, monkeypatch):
    monkeypatch.setattr(msc, "HTML_DIR", tmp_path / "coverage.jsonl.html")
    url = "https://www.example-store.com/p/linen-shirt-123456"
    result = await msc.scrape_one(_FakeCascade("<html><body>rendered by the browser layer</body></html>"), {"url": url})
    assert result["price"] is None
    assert diag.saved_html(tmp_path / "coverage.jsonl.html", "example-store.com", url) == "<html><body>rendered by the browser layer</body></html>"


@pytest.mark.asyncio
async def test_nothing_is_saved_when_the_cascade_saw_no_page(tmp_path, monkeypatch):
    monkeypatch.setattr(msc, "HTML_DIR", tmp_path / "html")
    await msc.scrape_one(_FakeCascade(""), {"url": "https://www.example-store.com/p/x-1"})
    assert not (tmp_path / "html").exists()


def test_discovery_uses_the_shared_chrome_identity():
    assert "chrome124" not in (SCRIPTS / "measure_store_coverage.py").read_text(encoding="utf-8")
    assert msc.CHROME_TARGET


@pytest.mark.asyncio
async def test_public_http_only_reads_a_guarded_store_page(tmp_path, monkeypatch):
    html = '''<script type="application/ld+json">{"@type":"Product","name":"Grey Desk Lamp",
        "offers":{"@type":"Offer","price":24.95,"priceCurrency":"USD","availability":"InStock"}}</script>'''
    urls = []
    guarded = []

    async def guard(request):
        guarded.append(str(request.url))

    def respond(request):
        urls.append(str(request.url))
        if request.url.path == "/old":
            return httpx.Response(302, headers={"location": "https://lamps.example/product/desk-lamp-12345"})
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    monkeypatch.setattr(msc, "_SSRF_GUARD_HOOKS", {"request": [guard]})
    monkeypatch.setattr(msc, "HTML_DIR", tmp_path)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond), follow_redirects=True,
                                 event_hooks={"request": [msc._check_public_store_request]}) as client:
        row = await msc.public_http_page(client, msc.ScraperCascade(), "https://www.lamps.example/old", "lamps.example")
    assert guarded == urls == ["https://www.lamps.example/old", "https://lamps.example/product/desk-lamp-12345"]
    assert (row["outcome"], row["price"], row["currency"], row["stock"]) == ("PRICE_RETURNED", 24.95, "USD", "in_stock")


@pytest.mark.asyncio
async def test_public_http_stops_off_site_redirect_before_request(monkeypatch):
    visited = []

    def respond(request):
        visited.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://unrelated.example/product/42"})

    monkeypatch.setattr(msc, "_SSRF_GUARD_HOOKS", {"request": []})
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond), follow_redirects=True,
                                 event_hooks={"request": [msc._check_public_store_request]}) as client:
        row = await msc.public_http_page(client, None, "https://store.example/p/42", "store.example")
    assert row["outcome"] == "OFF_SITE"
    assert visited == ["store.example"]


@pytest.mark.asyncio
async def test_public_http_refuses_oversize_body_before_parsing(monkeypatch):
    monkeypatch.setattr(msc, "PUBLIC_HTTP_MAX_BYTES", 100)
    response = httpx.Response(200, content=b"x" * 101, headers={"content-type": "text/html"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: response)) as client:
        row = await msc.public_http_page(client, None, "https://store.example/p/42", "store.example")
    assert (row["outcome"], row["price"]) == ("BODY_TOO_LARGE", None)


# -- discovery must not score a store on a page that is not a product page ---------------------------------------------------------------------
FIXTURES = Path(__file__).parent / "fixtures" / "html" / "not_product_pages"


@pytest.mark.parametrize("url,reason", [
    ("https://promo.11st.co.kr/view/p/20260312-nightmarketnew", "promo. subdomain"),
    ("https://topics.shopping.yahoo.co.jp/notice/archives/202608121855.html", "topics. subdomain"),
    ("https://stores.auction.co.kr/kgc1110", "stores. subdomain"),
    ("https://support.lenovo.com/in/en/solutions/ht002608", "support. subdomain"),
    ("https://biglots.com/department/department-seasonal-outdoor-living/", "department listing"),
    ("https://www.sony.com/ar-ae/audio-components/products/ps-lx3bt/video-transcript1", "video transcript of a product"),
    ("https://www.sierra.com/lp2/down-vs-synthetic-guide/", "/lp2/ section"),
    ("https://www.tchibo.de/kaffeeakademie/wiki/basteln-mit-kaffeefilter-ostern", "/wiki/ section"),
    ("https://usa.yamaha.com/news_events/2009/20090731_win-a-yamaha-keyboard-signed-by-sarah-mclachlan_a_us.html", "/news_events/ section"),
    ("https://www.crucial.com/catalog/crucial-pro-memory-ssd", "catalog landing page"),
    ("https://www.focal.com/de/konformitatserklarung-fur-die-europaische-union", "legal / compliance document"),
    ("https://hp.com/in-en/shop/accessories-by-product-type", "category / guide slug"),
    ("https://petco.com/pet-education/dog/pet-parenting/fall-pet-safety-guide", "category / guide slug"),
    ("https://www.myer.com.au/buy/0-2-tog-sleeping-bag", "myer.com.au landing page"),
    ("https://www.dji.com/altitude/5-things-to-try-with-your-new-black-friday-phantom-3", "dji.com landing page"),
    ("https://www.zeptonow.com/cn/paan-corner/cigarettes/cid/cd50825e-baf8-47fe-9abc-ed9556122a9a/scid/5bcbee47-7c83-4279-80f0-7ecc068496df", "/cid/ section"),
    ("https://www.lazada.sg/products/autolswtest-product-do-not-buy-202401261603-0-i2994236016.html", "placeholder test listing"),
])
def test_editorial_campaign_and_category_urls_are_not_product_candidates(url, reason):
    host = url.split("/")[2]
    # the store's registry domain is the host without its campaign/seller subdomain (promo.11st.co.kr is a page of 11st.co.kr)
    store = host.split(".", 1)[1] if host.split(".")[0] in ("promo", "topics", "stores", "support") else host.removeprefix("www.")
    assert msc.non_product_url_reason(url, "https://" + store) == reason


@pytest.mark.parametrize("url", [
    "https://www.diy.com/departments/troy-agran-multi-matt-patterned-porcelain-indoor-wall-floor-tile-pack-of-9-l-330mm-w-330mm/8691200654081_BQ.prd",   # a department-store path WITH a product id
    "https://www.chemistwarehouse.com.au/buy/118851/man-tan-aminotan-mousse-200ml",
    "https://www.footlocker.com/buy/flexible-shoes-for-toddlers-0adz07a",
    "https://www.sony.com/ar-ae/audio-components/products/ps-lx3bt",
    "https://www.dji.com/global/mini-4-pro",   # DJI's products are not under /altitude/ (its blog)
    "https://store.steampowered.com/app/1091500/Cyberpunk_2077/",
    "https://store.google.com/at/product/pixel_9",
    "https://www.example-store.com/en-us/catalog/product/view/id/48213/s/linen-shirt/",
    "https://www.example-store.com/p/linen-shirt-123456",
])
def test_genuine_product_urls_stay_candidates(url):
    assert msc.non_product_url_reason(url, "https://" + url.split("/")[2].removeprefix("www.")) is None


def test_a_store_whose_own_host_is_a_stores_or_promo_subdomain_is_not_filtered_by_its_name():
    assert msc.non_product_url_reason("https://stores.example.com/p/widget-123456", "https://stores.example.com") is None


def test_product_links_and_sitemap_entries_drop_non_product_addresses():
    page = ('<a href="/department/department-seasonal-outdoor-living/">Seasonal</a>'
            '<a href="/p/patio-chair-123456">Patio chair</a>'
            '<a href="https://promo.example-store.com/view/p/20260312-night-market">Night market</a>')
    assert msc._product_links(page, "https://example-store.com/", "https://example-store.com") == ["https://example-store.com/p/patio-chair-123456"]


@pytest.mark.parametrize("fixture,url,expected", [
    ("stockx_404.html", "https://stockx.com/de-de/00s-adidas-practice-t-shirt", "error page (h1: 404)"),
    ("sierra_something_went_wrong.html", "https://www.sierra.com/lp2/down-vs-synthetic-guide/", "error page (title: Sierra.com: Something went wrong)"),
    ("crucial_catalog_article.html", "https://www.crucial.com/catalog/crucial-pro-memory-ssd", "og:type article"),
    ("tchibo_wiki_article.html", "https://www.tchibo.de/kaffeeakademie/wiki/basteln-mit-kaffeefilter-ostern", "og:type article"),
    # Steam serves a mature-rated app's URL as its birth-date prompt: the page declares its own route, and it has no price because it is not the app page
    ("steam_agecheck.html", "https://store.steampowered.com/app/1091500/Cyberpunk_2077/?snr=1_4_seasonalsale__tab-TopGrossing", "age verification page (route /agecheck/)"),
    # a JavaScript shell merely LACKS product markup: that is an extractor gap to be reported, never evidence that the page is not a product
    ("fanatical_js_shell.html", "https://www.fanatical.com/de/game/onimusha-way-of-the-sword", None),
    ("oneplus_js_shell.html", "https://www.oneplus.in/oneplus-nord-ce6-lite", None),
])
def test_only_positive_evidence_marks_a_page_as_not_a_product(fixture, url, expected):
    assert msc.non_product_page_reason(url, (FIXTURES / fixture).read_text(encoding="utf-8")) == expected


def test_a_steam_app_page_is_not_mistaken_for_the_age_gate():
    app_page = ('<html><head><title>Half-Life 2 on Steam</title><script type="application/json" id="valve-ssr-data">{"route":"/app/:id/:slug","cdn":"cdn.fastly.steamstatic.com",'
                '"loaderData":[]}</script></head><body><div class="game_purchase_price price" data-price-final="999">$9.99</div></body></html>')
    assert msc.non_product_page_reason("https://store.steampowered.com/app/220/HalfLife_2/", app_page) is None


def test_a_page_with_product_markup_is_never_marked_not_a_product():
    html = '<html><head><title>404 Series Speaker</title><meta property="og:type" content="product"></head><body><h1>404 Series Speaker</h1></body></html>'
    assert msc.non_product_page_reason("https://shop.example.com/speakers/404-series", html) is None


def test_classify_separates_not_a_product_from_a_real_failure():
    assert msc.classify({"price": None, "not_product_page": "error page (h1: 404)"}, None) == "NOT_A_PRODUCT"
    assert msc.classify({"price": None}, None) == "NO_PRICE"
    assert msc.classify({"price": None, "out_of_stock": True}, None) == "OUT_OF_STOCK"


@pytest.mark.asyncio
async def test_pages_that_are_not_products_do_not_use_up_a_try_and_the_next_candidate_is_looked_at(monkeypatch):
    seen = []

    async def fake_scrape_one(cascade, product):
        seen.append(product["url"])
        if "article" in product["url"]:
            return {"url": product["url"], "price": None, "layer": "FAILED", "not_product_page": "og:type article"}
        return {"url": product["url"], "price": None, "layer": "FAILED"}   # a real failure to extract: no evidence the page is not a product

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/article-{i}-123456"} for i in range(2)] + [{"url": f"https://{domain}/p/widget-{i}-123456"} for i in range(6)], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert record["outcome"] == "NO_PRICE", "the two article pages are not what decides the store"
    assert [u.split("/")[-1][:7] for u in seen] == ["article", "article", "widget-", "widget-", "widget-", "widget-"], "the four real tries still happen after the two skipped pages"


@pytest.mark.asyncio
async def test_a_priced_page_after_skipped_ones_decides_the_store(monkeypatch):
    seen = []

    async def fake_scrape_one(cascade, product):
        seen.append(product["url"])
        if "article" in product["url"]:
            return {"url": product["url"], "price": None, "layer": "FAILED", "not_product_page": "og:type article"}
        return {"url": product["url"], "price": 19.0, "currency": "USD", "title": "Widget", "layer": "L2_CURL_CFFI", "source": "PAGE_STRUCTURED", "corroboration": "single"}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/article-{i}-123456"} for i in range(2)] + [{"url": f"https://{domain}/p/widget-{i}-123456"} for i in range(3)], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert record["outcome"] == "STRUCTURED_OK" and len(seen) == 4


@pytest.mark.asyncio
async def test_skipped_pages_are_capped_so_a_store_cannot_run_past_its_time_budget(monkeypatch):
    seen = []

    async def fake_scrape_one(cascade, product):
        seen.append(product["url"])
        return {"url": product["url"], "price": None, "layer": "FAILED", "not_product_page": "error page (h1: 404)"}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/gone-{i}-123456"} for i in range(msc.CANDIDATES)], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert record["outcome"] == "NO_PRODUCT_FOUND"
    assert len(seen) == msc.MAX_ATTEMPTS + msc.MAX_SKIPPED, "at most the four tries plus two skipped pages are scraped, whatever discovery returned"
    assert msc.STORE_TIMEOUT >= 900 + msc.MAX_SKIPPED * msc.PER_URL_TIMEOUT, "the outer per-store timeout must cover the pages the cap allows"


@pytest.mark.asyncio
async def test_a_store_whose_every_page_is_not_a_product_is_unknown_coverage_not_a_failure(monkeypatch):
    async def fake_scrape_one(cascade, product):
        return {"url": product["url"], "price": None, "layer": "FAILED", "not_product_page": "error page (h1: 404)"}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/gone-{i}-123456"} for i in range(3)], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert record["outcome"] == "NO_PRODUCT_FOUND" and len(record["pages"]) == 3


@pytest.mark.asyncio
async def test_a_pinned_page_that_is_now_known_to_be_editorial_is_dropped_and_the_store_rediscovered(monkeypatch):
    calls = []

    async def fake_scrape_one(cascade, product):
        calls.append(product["url"])
        return {"url": product["url"], "price": 19.0, "currency": "USD", "title": "Widget", "layer": "L2_CURL_CFFI", "source": "PAGE_STRUCTURED", "corroboration": "single"}

    async def fake_discover(session, domain, cascade=None):
        return [{"url": f"https://{domain}/p/live-widget-123456"}], True, "sitemap"

    monkeypatch.setattr(msc, "scrape_one", fake_scrape_one)
    monkeypatch.setattr(msc, "discover", fake_discover)
    monkeypatch.setitem(msc.PINS, "shop.example.com", ["https://shop.example.com/department/department-seasonal-outdoor-living/"])
    record = await msc.measure_store({"name": "Shop", "domain": "shop.example.com", "country": "US"}, None, None)
    assert calls == ["https://shop.example.com/p/live-widget-123456"] and record["discovery"] == "sitemap"


@pytest.mark.asyncio
async def test_scrape_one_records_positive_non_product_evidence_but_not_for_a_wall(monkeypatch):
    class _Cascade:
        def __init__(self, html, failure):
            self._html, self._failure = html, failure

        async def scrape(self, url):
            from app.scraper.cascade import LAST_FAILURE_REASON, note_seen_page
            note_seen_page(self._html, rendered=True)
            LAST_FAILURE_REASON.set(self._failure)
            return None, "FAILED"

    monkeypatch.setattr(msc, "HTML_DIR", None)
    html = (FIXTURES / "stockx_404.html").read_text(encoding="utf-8")
    url = "https://stockx.com/de-de/00s-adidas-practice-t-shirt"
    assert (await msc.scrape_one(_Cascade(html, ""), {"url": url})).get("not_product_page") == "error page (h1: 404)"
    assert "not_product_page" not in await msc.scrape_one(_Cascade(html, "CAPTCHA_TRIGGERED"), {"url": url})


# -- company / support / campaign pages and two-hop discovery -------------------------------------------------------------------------------
@pytest.mark.parametrize("url", [
    "https://www.lego.com/da-dk/aboutus/lego-group/fan-engagement-and-programs",
    "https://www.saatva.com/press-room/announcements/saatva-expands-sleep-essentials",
    "https://www.sealy.com/how-will-i-receive-my-card/",
    "https://ouraring.com/clinical-and-science-experts",
    "https://www.nikon.com/company/sustainability/highlight/1803_laos/",
    "https://chainreactioncycles.com/frasers-plus-exclusive-prices",
    "https://www.footasylum.com/last-chance-collection-up-to-60-off-/",
])
def test_company_support_and_campaign_pages_are_not_product_candidates(url):
    assert msc.non_product_url_reason(url, "https://" + url.split("/")[2]) is not None


@pytest.mark.parametrize("url", [
    "https://shop.example/products/support-pillow",           # the word appears inside a product slug, not as a path segment
    "https://shop.example/p/community-chair-12345678",
    "https://shop.example/help-desk-chair/p/123456",
    "https://shop.example/products/best-sellers-gift-box",
])
def test_a_product_slug_that_merely_contains_a_section_word_is_kept(url):
    assert msc.non_product_url_reason(url, "https://shop.example") is None


def test_category_links_skip_products_company_pages_and_other_hosts_and_put_category_like_ones_first():
    html = (
        '<a href="/about-us/">a</a><a href="/blog/post-1">b</a><a href="/zzz-landing">c</a><a href="/women/dresses">d</a>'
        '<a href="/p/blue-dress-123456">product</a><a href="https://other.example/women">e</a><a href="/logo.png">f</a><a href="/collections/new">g</a>'
    )
    links = msc._category_links(html, "https://shop.example/", "https://shop.example")
    assert "https://shop.example/women/dresses" in links and "https://shop.example/collections/new" in links
    assert links.index("https://shop.example/women/dresses") < links.index("https://shop.example/zzz-landing")
    assert not any(x for x in links if "about-us" in x or "blog" in x or "/p/blue-dress" in x or "other.example" in x or x.endswith(".png"))


@pytest.mark.asyncio
async def test_a_home_page_without_product_links_is_followed_into_its_category_pages(monkeypatch):
    pages = {
        "https://shop.example/": '<a href="/women/dresses">Dresses</a>',
        "https://shop.example/women/dresses": '<a href="/p/blue-dress-123456">Blue dress</a><a href="/p/red-dress-654321">Red dress</a>',
    }

    async def fake_get(session, url, timeout=20):
        return type("R", (), {"text": pages[url], "url": url})() if url in pages else None

    monkeypatch.setattr(msc, "_get", fake_get)
    found, reachable = await msc._homepage_products(None, "https://shop.example", None)
    assert reachable and found and all("/p/" in u for u in found)


@pytest.mark.parametrize("url,country,rejected", [
    ("https://www.sony.com/ar-ae/audio-components/products/ps-lx3bt", "US", True),
    ("https://www.lenovo.com/dz/fr/p/laptops/legion-5", "US", True),
    ("https://www.hp.com/us-en/shop/pdp/laptop-14", "US", False),
    ("https://www.dell.com/en-us/shop/laptop/spd/xps", "US", False),
    ("https://www.apple.com/shop/buy-iphone", "US", False),
    ("https://www.apple.com/in/shop/buy-iphone", "IN", False),
    ("https://www.apple.com/ae/shop/buy-watch", "IN", True),
    ("https://shop.example/de-de/p/kettle-123456", "GLOBAL", False),   # GLOBAL stores are ranked, not rejected
])
def test_a_pinned_page_must_belong_to_the_stores_own_market(url, country, rejected):
    assert bool(msc.locale_reason(url, country)) is rejected


def test_global_stores_prefer_their_own_or_english_market_when_choosing_pages(monkeypatch):
    monkeypatch.setitem(msc._COUNTRY_OF, "mixed.example", "GLOBAL")
    urls = ["https://mixed.example/ar-ae/p/a-111111", "https://mixed.example/de-de/p/b-222222", "https://mixed.example/p/c-333333", "https://mixed.example/en-gb/p/d-444444"]
    chosen = msc.choose_candidates(urls, "mixed.example")
    assert chosen == ["https://mixed.example/p/c-333333"]


def test_protection_plans_and_gift_cards_are_not_products_to_measure(monkeypatch):
    monkeypatch.setitem(msc._COUNTRY_OF, "shop.example", "US")
    urls = ["https://shop.example/site/geek-squad-protection/6003001.p", "https://shop.example/gift-card/200", "https://shop.example/site/blue-kettle/7771234.p"]
    assert msc.choose_candidates(urls, "shop.example") == ["https://shop.example/site/blue-kettle/7771234.p"]


def test_candidates_come_from_the_stores_biggest_address_shapes_not_every_nth_address(monkeypatch):
    monkeypatch.setitem(msc._COUNTRY_OF, "tpl.example", "US")
    products = [f"https://tpl.example/p/blue-widget-model-{i}/{1000000 + i}" for i in range(40)]
    others = ["https://tpl.example/brands/acme-tools", "https://tpl.example/about-the-company", "https://tpl.example/stories/our-founders-story",
              "https://tpl.example/how-to/choose-a-kettle-guide"]
    mixed = others[:2] + products[:20] + others[2:] + products[20:]
    chosen = msc.choose_candidates(mixed, "tpl.example")
    assert chosen and all("/p/blue-widget" in u for u in chosen), chosen
    assert len(set(chosen)) == len(chosen)


def test_url_template_blanks_the_variable_parts():
    assert msc.url_template("https://x.example/en-us/p/trail-running-shoe/12345678") == "L/p/S/#"
    assert msc.url_template("https://x.example/product/abc123def.html") == "product/#"


@pytest.mark.asyncio
async def test_the_other_market_fallback_actually_measures_the_other_market_pages(monkeypatch):
    """A US store whose only known priced pages are another market's: the own-market round finds nothing, the fallback must be allowed to use those pages."""
    measured = []

    async def priced(cascade, product):
        measured.append(product["url"])
        return {"url": product["url"], "price": 59.0, "currency": "EUR", "layer": "L2_CURL_CFFI", "source": "PAGE_STRUCTURED", "seconds": 0.1}

    async def nothing(session, domain, cascade=None):
        return [], True, "none"

    monkeypatch.setattr(msc, "scrape_one", priced)
    monkeypatch.setattr(msc, "discover", nothing)
    monkeypatch.setitem(msc._COUNTRY_OF, "market.example", "US")
    monkeypatch.setitem(msc.PINS, "market.example", ["https://market.example/de-de/p/kettle-1234567"])
    monkeypatch.setitem(msc.OTHER_MARKET_PINS, "market.example", ["https://market.example/de-de/p/kettle-1234567"])
    record = await msc.measure_store({"name": "Market", "domain": "market.example", "country": "US"}, None, None)
    assert measured == ["https://market.example/de-de/p/kettle-1234567"] and record["discovery"] == "other_market_pin"
    assert record["outcome"] in ("STRUCTURED_OK", "DOM_ONLY", "DOM_CORROBORATED", "ID_VERIFIED")


@pytest.mark.parametrize("text", ["This site has been retired.", "We are shutting down. Thank you for shopping with us.", "Our shop is now closed", "The company has ceased trading."])
def test_a_page_saying_the_store_is_gone_is_a_store_fact_not_an_extractor_failure(text):
    html = f"<html><head><title>Goodbye</title></head><body><h1>Goodbye</h1><p>{text}</p></body></html>"
    assert "closed" in (msc.non_product_page_reason("https://gone.example/p/kettle", html) or "")


def test_a_product_page_that_mentions_closing_hours_is_still_a_product_page():
    html = ('<html><head><title>Kettle</title><script type="application/ld+json">{"@type":"Product","name":"Kettle","offers":{"price":"19.99","priceCurrency":"USD"}}</script></head>'
            "<body><h1>Kettle</h1><p>Our returns desk is closed on Sundays.</p></body></html>")
    assert msc.non_product_page_reason("https://shop.example/p/kettle-123456", html) is None


@pytest.mark.parametrize("path", ["/pc-hd/p_123HDR44/Sony-HDR.html", "/tv-lg/oled-c3-55", "/pet-id/tag-gold-heart", "/new-in/linen-shirt-123456"])
def test_two_letters_after_a_hyphen_are_not_a_locale_unless_the_pair_is_language_and_country(path):
    assert msc.locale_reason("https://shop.example" + path, "US") is None


@pytest.mark.parametrize("path", ["/products/wine-gift-basket", "/products/coffee-gift-set", "/p/skincare-planner-2026", "/products/subscription-box-organizer-tray"])
def test_junk_words_match_whole_words_only(path):
    assert not msc._NOT_A_GOOD_RE.search(path)


def test_single_hyphen_product_slugs_form_one_address_shape(monkeypatch):
    monkeypatch.setitem(msc._COUNTRY_OF, "slug.example", "US")
    urls = [f"https://slug.example/shop/product-{n}" for n in ("arc", "beam", "move", "roam", "ray", "sub", "five", "one", "era", "ace")]
    assert len(msc.choose_candidates(urls, "slug.example")) >= 4


# --- page selection rules found by reading the pages the 2026-10-17 run measured (every URL below is a page that run read and scored as a store's "product") ---
@pytest.mark.parametrize("url,base", [
    ("https://t19.email.hm.com/r/3Fid3Dh474988dd-209d-4f7a-b6db-ecc74c7938cc,18cd6d9a,f3686c29", "https://www.hm.com"),       # an e-mail tracking redirect
    ("https://helpdesk.drop.com/hc/en-us/sections/44214114564241-Troubleshooting", "https://drop.com"),                         # the help centre
    ("https://customerservice.costco.ca/app/answers/list/p/2186/categoryRecordID/RN_PRODUCT_2186", "https://www.costco.ca"),    # "priced" a help page once
    ("http://house.dz.jumia.com/vente-dappartement-promotionnel-de-type-f5-dans-une-tres-belle-residence-42191-29.html", "https://www.jumia.com"),
    ("https://deals.zm.jumia.com/woodlands-3-bedroomed-for-rent-near-crossroads-mall-pid5357300", "https://www.jumia.com"),
    ("https://www.cambridgeaudio.com/row/en/retailer/richer-sounds-london-southgate", "https://www.cambridgeaudio.com"),
    ("https://www.cambridgeaudio.com/row/en/faqs/can-i-connect-two-pairs-speakers", "https://www.cambridgeaudio.com"),
    ("https://www.barkbox.com/themes/night-at-the-squeakeasy", "https://www.barkbox.com"),
    ("https://www.cyberpuerta.mx/acerca-de-la-comunidad/", "https://www.cyberpuerta.mx"),
    ("https://kogan.com/au/why-choose-freight-protection/", "https://www.kogan.com/au"),
    ("https://www.mercadolibre.com.mx/gz/account-verification", "https://www.mercadolibre.com.mx"),
    ("https://torrid.com/todays-deals/", "https://torrid.com"),
    ("https://fanatical.com/en/best-games-of-2025", "https://www.fanatical.com"),
    ("https://media.bergdorfgoodman.com/f_auto,q_auto/w_1200,h_1500/01/bg_5044816_100258_m", "https://www.bergdorfgoodman.com"),   # a product IMAGE
])
def test_pages_that_are_not_products_are_not_picked(url, base):
    assert msc.non_product_url_reason(url, base)


@pytest.mark.parametrize("url,base", [
    ("https://www.cyberpuerta.mx/bundle-kingston-fury-mk1/", "https://www.cyberpuerta.mx"),
    ("https://www.eg.jumia.com/The-DL-Sneakers-%E2%80%93-Black-%26-White-79787.html", "https://www.jumia.com"),
    ("https://www.jumia.com.ng/apple-iphone-15-128gb-black-12345.html", "https://www.jumia.com"),
    ("https://shop.example/products/retailer-grade-mop-123456", "https://shop.example"),                 # a slug that merely contains the word
    ("https://shop.example/products/theme-park-lego-set-98765", "https://shop.example"),
    ("https://drop.com/buy/sennheiser-hd-6xx", "https://drop.com"),
    ("https://www.hm.com/en_in/productpage.1234567001.html", "https://www.hm.com"),
])
def test_real_product_addresses_are_not_rejected_by_those_rules(url, base):
    assert not msc.non_product_url_reason(url, base)


@pytest.mark.parametrize("title", ["Site Error: Books-A-Million Online", "301 Moved Permanently", "undefined", "Page Not Found"])
def test_error_titles_mean_the_page_is_not_a_product(title):
    assert msc._ERROR_PAGE_RE.search(title)


def test_a_product_title_that_contains_the_word_undefined_is_not_an_error_page():
    assert not msc._ERROR_PAGE_RE.search("Undefined Behaviour: a book about C")


@pytest.mark.asyncio
async def test_pages_a_stores_api_returns_go_through_the_same_junk_filters(monkeypatch):
    """fluance.com's search API answered with its extended-warranty pages and the harness scored the warranty as the store's product."""
    async def fake_api(_session, _domain):
        return ["https://www.fluance.com/1-year-extended-warranty-for-rt87wh2mblue.html", "https://www.fluance.com/fluance-ringo-bluetooth-speaker.html"]
    monkeypatch.setattr(msc, "_search_api_products_raw", fake_api)
    assert await msc._search_api_products(None, "fluance.com") == ["https://www.fluance.com/fluance-ringo-bluetooth-speaker.html"]


def test_an_inr_page_far_from_the_feed_price_is_wrong_not_localised(monkeypatch):
    """Only a gap the size of the USD rate (within 6%) is "the store localised the price"; gynoveda.com read 20,634.8 against a feed of 499.0, and a 100x paisa/rupee error
    (49,900 against 499) also looks like an exchange rate if any gap between 75 and 130 is accepted."""
    monkeypatch.setattr(msc, "_usd_inr", lambda: 88.0)
    base = {"currency": "INR", "domain": "gynoveda.com", "source": "PAGE_DOM"}
    assert msc.classify({**base, "price": 20634.8}, 499.0) == "WRONG"
    assert msc.classify({**base, "price": 49900.0}, 499.0) == "WRONG"            # 100x: a paisa/rupee slip, not the USD rate
    assert msc.classify({**base, "price": 8800.0}, 100.0) == "DOM_ONLY"          # exactly the USD rate: a USD feed shown in rupees to an Indian visitor
    assert msc.classify({**base, "price": 499.0}, 499.0) == "VERIFIED_FEED"
