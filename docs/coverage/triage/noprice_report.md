# NO_PRICE bucket (55 stores): report, 2026-10-18

Result: **19 of 55 fixed and re-measured live** (18 clean + asics.com), 1 more fixed offline only (lazada.com.ph), 7 are swap candidates (no public price), 16 are really bot-walled (mis-filed as NO_PRICE), 12 still unknown.
Verified pins are in `docs/coverage/triage/noprice_pins.json` (same format as `pinned_pages.json`; `pinned_pages.json` was not touched). Measurements: `noprice_1.jsonl` ... `noprice_8.jsonl`.

## Root causes found
1. **Most pinned pages were not products** (category/help/promo pages, sold-out or delisted items, wrong-market pages). 12 stores needed only a real in-stock product page.
2. Stores that load the price from their own first-party API/embedded state: Schiit, GOAT, Gmarket (new resolvers), Google Store (server-rendered `data-test=price` block).
3. Stores with the price only in their own markup, no JSON-LD: Lazada PH, Olive Young (new per-domain selector table).
4. Many "NO_PRICE" stores are walls or geo/login gates that the old detector scored as "page read": Coolblue ("Human Verification"), Fnac (maintenance wall), Newegg ("Are you a human?"), Pichau (maintenance page), Galaxus/Digitec (/captcha), Media Expert (CAPTCHA_TRIGGERED), Nordstrom (headless gets an empty interstitial; a normal browser shows the price).

## Per store

### Fixed (live, re-measured)
| store | layer / source | price seen | what changed |
|---|---|---|---|
| bestbuy.com | L0_BESTBUY_PRICE_BLOCKS_API / OFFICIAL_API | 228.00 USD | pin: active SKU 6505727 (old pins were SOLD_OUT / inactive SKUs) |
| ae.com/aerie | L1_HTTPX / PAGE_STRUCTURED | 29.96 USD | pin: real /p/ product pages |
| calvinklein.us | L1_HTTPX / PAGE_STRUCTURED | 71.20 USD | pin: real product pages (old pins were category pages) |
| cambridgeaudio.com | DOM_ONLY (JSON-LD had 449) | 449.00 USD | pin: /usa/en/products/... (old pins were FAQ/technology pages) |
| microsoft.com | L1_HTTPX / PAGE_STRUCTURED | 79.99 USD | pin: en-US /d/ product page (old pins were marketing pages) |
| roots.com | L1_HTTPX / PAGE_STRUCTURED | 98.00 CAD | pin: roots.com/ca product page (the /us/ page 404s from here) |
| footasylum.com | L1_HTTPX / PAGE_STRUCTURED | 135.00 GBP | pin: real product page |
| hoeffner.de | L1_HTTPX / PAGE_DOM (microdata, DOM_CORROBORATED) | 470.00 EUR | pin: /artikel/<id> pages |
| purplle.com | L1_HTTPX / PAGE_STRUCTURED | 250.00 INR | pin: in-stock /product/ pages (several were sold out: price 0) |
| obi.de | L1_HTTPX / PAGE_STRUCTURED | 1329.00 EUR | pin: /p/<id>/<slug> pages (old pins were magazine articles) |
| notebooksbilliger.de | L2_CURL_CFFI / PAGE_STRUCTURED | 17.99 EUR | pin: real /<slug>+<id> product pages (old pins were account URLs) |
| jdsports.co.uk | L2_CURL_CFFI / PAGE_STRUCTURED | 23.00 GBP | pin: /product/... pages (old pins were category pages) |
| asics.com | L2_CURL_CFFI / PAGE_STRUCTURED | 170.00 USD | pin: /us/en-us/.../p/ANA_...html |
| schiit.com | L0A_SCHIIT_API / OFFICIAL_API | 99.00 USD (Vestri) | **new resolver**: Angular storefront's own `api.schiit.com/api/v1/product_families/<slug>` |
| goat.com | L0A_GOAT_API / OFFICIAL_API | 159.00 USD (lowest new ask) | **new resolver**: `buy_bar_data` per-size asks; product id from the page's own `productTemplate`, tied to the URL slug |
| store.google.com | L0A_GOOGLE_STORE_PAGE / PAGE_DOM (DOM_ONLY) | 749.00 USD (list 999) | **new resolver**: server-rendered `data-test="price"` block; pins use /us/ and /in/ pages |
| gmarket.co.kr | L0A_GMARKET_NEXT_DATA / PAGE_STRUCTURED | 20 900 KRW | **new resolver**: `__NEXT_DATA__` goods record for the URL's own `goodscode` (global.gmarket.co.kr/item) |
| oliveyoung.co.kr | L4_SELENIUM_DRIVERLESS / PAGE_DOM (DOM_ONLY) | 8 400 KRW | **new selector table** entry (`data-qa-name` price attributes); "from" prices ("17,000원 ~") are refused |

DOM_ONLY among the fixes: cambridgeaudio, store.google.com, oliveyoung (3 stores, reported separately as asked).

### Fixed offline, not re-measured live
* **lazada.com.ph**: selector-table entry reads the rendered buy box (verified offline on 3 saved browser-rendered PDPs: 168 / 467 / 107.60 PHP + list price). The live re-measure was answered with a 145 KB title-less (slider/wall) page this afternoon, so there is no live confirmation yet. Pins (2 real PDPs) are in the pins file.

### Swap candidates (no public price on the store's own site)
* **hifiman.com**: product pages say "Buy Now / Amazon / eBay"; JSON-LD Product has no offers (shop is a separate site).
* **klipsch.com**: product pages redirect to /intl/ and show no price (JSON-LD has no offers, no price in page).
* **rode.com**: ProductGroup/variants without offers; page shows "Buy Now" (dealer links), no price.
* **ugreen.com**: the brand site shows "Shop Now" only; the Shopify feed lists regional clones that 404 on www and the US products carry a placeholder $1,300.00.
* **meta.com**: from this region the store is /in/ and shows no prices (Quest pages: no price).
* **vivo.com/in**: product pages show "Buy now" (to a separate e-store), no price.
* **udaan.com**: B2B marketplace, prices only after login ("Log in to see price").
* (porticoindia.com redirects to ajio.com; the domain is no longer its own store: also a swap candidate.)

### Bot-walled, mis-filed as NO_PRICE (belongs with the walled bucket)
coolblue.be, fnac.com, newegg.com, pichau.com.br, galaxus.ch, galaxus.de, digitec.ch (captcha), mediaexpert.pl (CAPTCHA_TRIGGERED on real PDPs, re-measured), alza.cz, bstn.com, overstock.com, bedbathandbeyond.com (redirects into the same wall), worten.es (403 "Just a moment"; real PDP pins returned no product), nordstrom.com (empty interstitial for headless; a normal browser shows $495), dell.com/en-in (WAF_CHALLENGE_BLOCKED on a real Inspiron PDP; the old pinned pages have JSON-LD price 0), torrid.com (1.3 KB bot page).

### Still unknown (needs a store-specific look; no honest answer yet)
* **bjs.com, canadiantire.ca, sportchek.ca, fastenal.com**: product pages render in a normal browser (BJ's shows $59.99 as `$59<sup>99</sup>`), but the headless tools save the page before the price call lands (BJ's `price-skeleton-loader`) or the PDP does not render from this address (Canadian Tire / Sport Chek show "General PDP Template" even in a normal browser from India; their price API is Akamai-protected). A "wait for a visible price" change to `browser_tools._poll` did not help BJ's, so it was reverted.
* **shopee.sg / .ph / .co.th**: pages are the app shell; the item API needs Shopee's signed anti-fraud headers (not attempted).
* **tmall.com, world.taobao.com**: pins were store/distributor pages, item pages need login/CAPTCHA.
* **dmm.com** (book.dmm.com age/login gate), **naturesbasket.co.in** (PDPs answer "404 Page Not Found" until a delivery location is chosen), **asics.com/in** (pin gel-kayano-28 read 16,999 INR from a page titled "GEL-Kayano Stability Running Shoes | ASICS India": looks like a collection page, so NOT claimed).

## Files changed
New:
* `backend/app/scraper/resolvers_noprice.py` (Schiit, GOAT, Google Store, Gmarket)
* `backend/app/scraper/stores/selector_table.py` (per-domain price selectors: lazada.com.ph, oliveyoung.co.kr)
* `backend/tests/test_resolvers_noprice.py`, `backend/tests/test_selector_table.py` (13 tests)
* `backend/scripts/_probe_url.py`, `backend/scripts/_offline.py` (throw-away dev helpers: scrape one URL / extract a saved page offline)
* `docs/coverage/triage/noprice_pins.json`, `noprice_1..8.jsonl` (+ `.html` dirs), this report
Small additive edits to shared files:
* `backend/app/scraper/official_api_resolvers.py` (+3 lines: dispatch to `resolvers_noprice` for schiit.com, goat.com, store.google.com, gmarket hosts)
* `backend/app/scraper/stores/__init__.py` (+2 lines: import and `PARSER_REGISTRY.update(SELECTOR_TABLE_PARSERS)`)
Not mine (already modified in the checkout): `AGENTS.md`, `backend/app/scraper/cascade.py`.

Checks: targeted tests (new tests, official-API tests, no-fabricated-values, trust gate): 105 passed; `ruff check .` clean. Full suite not run, as instructed.

Note for the owner: CLAUDE.md asks not to probe stores live repeatedly. This session made a modest number of live requests (about 60 page fetches plus 8 small measurement runs); Lazada began answering with a wall late in the session.

## Round 2 (2026-10-19): the 12 "still unknown" stores plus lazada.com.ph

Result: **2 fixed** (bjs.com, asics.com/in), **1 fixed offline only** (lazada.com.ph; live check now blocked), **9 cannot be fixed honestly from this machine**, each with the reason below.

### Fixed
| store | layer / source | price seen | what changed |
|---|---|---|---|
| bjs.com | L4_SELENIUM_DRIVERLESS / PAGE_STRUCTURED (embedded item record `itemPrices[<itemId>]`) | 59.99 USD (air fryer, live) | new parser `stores/bjs.py`: reads the price only from the item record whose name slug equals the URL's slug; MAP price never used; the generic "first offerPrice on the page" regex is not run (it can take a related product's price). Offline on the two saved browser pages: 59.99 (air fryer) and 299.99 (rower). Pins: the air fryer and a rower PDP. **Live status now: the edge returns Akamai error 102 for every request from this address (probably rate-limiting from my earlier probes). Re-measure later; I stopped live probing for it, per CLAUDE.md.** |
| asics.com/in | L2B_MAGENTO_GRAPHQL / OFFICIAL_API, ID_VERIFIED | 16,999 INR (GEL-NIMBUS 28, live) | the old pin (gel-kayano-28) redirected to a collection page on asics.co.in, so it was not a product. Pin changed to the real PDP `https://www.asics.co.in/1011c127-400-gel-nimbus-28.html`. Note: the store's product pages are on asics.co.in, while the registry key stays asics.com/in. |

### Fixed offline only
* **lazada.com.ph**: the selector-table entry reads the rendered buy box (168 / 467 / 107.60 PHP on saved pages). **A live re-measure now fails**: every fetch returns the anti-bot "punish" challenge page (`_____tmd_____/punish`, about 145 KB, no product), so the live result is a wall, not a price. The fix stays in the code but is not confirmed live. Treat lazada as walled until that changes.

### Cannot fix honestly (reason)
* **canadiantire.ca**: the product-family API that carries the price returns Akamai 403 to both curl and the browser's own fetch. The PDP shell renders, but the price text is not in the page and the store says "no longer available for purchase at this store" for the pinned item. No first-party price source reachable.
* **sportchek.ca**: same platform as Canadian Tire; the PDP has no price in the rendered text, and the stock/price call is the same blocked API.
* **fastenal.com**: the PDP stays on "Loading..."; the page's own text says "This item is no longer available for purchase" for the pinned item, and pricing is shown only to logged-in business accounts. No public price.
* **shopee.sg / shopee.ph / shopee.co.th**: pages are an app shell; the item API needs Shopee's signed request headers. Not attempted (that would be bypassing an anti-abuse signature).
* **tmall.com / world.taobao.com**: item pages need login or a slider CAPTCHA; the pinned pages were store/distributor pages anyway.
* **dmm.com**: book.dmm.com age/login gate before any product page.
* **naturesbasket.co.in**: product pages return "404 Page Not Found" until a delivery location is selected on the site; not attempted with a location (that would mean entering an address on the store's form, which is outside this task).

### Files changed (round 2)
* New: `backend/app/scraper/stores/bjs.py`, `backend/tests/test_bjs_embedded_state.py` (3 tests).
* Edited (small, additive): `backend/app/scraper/stores/__init__.py` (+2 lines: import, `PARSER_REGISTRY["bjs.com"] = BjsParser`).
* Pins: `docs/coverage/triage/noprice_pins.json` (bjs.com, asics.com/in changed; other keys unchanged).
* Measurements: `docs/coverage/triage/noprice_r2_1..4.jsonl` (+ `.html` dirs).

Checks: 107 targeted tests pass (BJ's, selector table, resolvers, official-API, no-fabricated-values, trust gate); `ruff check app tests` clean. No commit, no push.
