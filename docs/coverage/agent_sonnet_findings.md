# agent_sonnet findings (68 stores, live probe 2026-10-13/14)

Method: one store at a time, curl_cffi impersonating CHROME_TARGET, <=10 requests per store (all within budget; max 10), >=16 s between requests to one host, 5 s between stores; every request logged in probe_log_sonnet.jsonl (scratchpad). Extraction tested OFFLINE with `ScraperCascade().extract_from_rendered_html(html, url)` on the saved responses. Fixtures: backend/tests/fixtures/html/agent_sonnet/<domain>.html. Pins: docs/coverage/agent_sonnet_pins.json (only pages the extractor prices AND whose price is visible in the HTML).

## Counts

| class | stores |
|---|---|
| PRICED_BY_EXISTING_EXTRACTOR | 21 |
| EXTRACTOR_GAP | 6 |
| JS_ONLY | 9 |
| WALLED | 6 |
| GEO_GATE | 5 |
| NO_SHOP | 11 |
| DEAD | 10 |
| total | 68 |

Pins: 21 stores. Another 6 stores are priced by the extractor only after a small rule (EXTRACTOR_GAP), 9 need a JSON/XHR (JS_ONLY), 6 are walled, 5 geo-gated.

## Extractor / gate rules found (ordered by stores recovered or errors avoided)

1. **Locale/storefront of the pin, not the extractor** (logitech.com, logitechg.com, lenovo.com, lenovo.com/in, creative.com, marksandspencer, ae.com): 7 stores were 'no price' only because the pinned locale does not sell (JSON-LD lowPrice/price = 0, or no price at all). Same slug on en-us / us/en / in/en / us.creative.com is priced by the unchanged extractor. Rule for the harness: skip a locale whose Product JSON-LD price is 0; prefer the registry's own country prefix.
2. **Listing/landing pins** (abebooks, barnesandnoble, boxlunch, hottopic, burrow, eprice, indiamart, castorama, purple, onepeloton, zivame, wickes, hydrow): the old harness pinned category, article, store-locator or marketing pages. Real PDP patterns: `/product/<slug>/<id>.html`, `/w/<slug>/<id>`, `/<slug>/p/<id>`, `/proddetail/<slug>-<id>.html`, `/<name>/d-<sku>`, `<slug>/<ean>_CAFR.prd`, flat `/<slug>.html`, `/shop/bike`.
3. **JSON-LD sub-offer currency** (microsoft.com): `_parse_product_node` loses AggregateOffer.priceCurrency when sub-offers use `currency`; a wrong currency label passes the gate. One-line fix: inherit parent priceCurrency / accept `currency`.
4. **Structured price strings with 3 decimals** (raymourflanigan.com): `parse_numeric_price` lets price-parser read '997.450' as 997,450 and the ceiling gate then drops the page. Skip the arbiter for structured sources with a plain `^\d+(\.\d+)?$` string.
5. **Magento old-price vs special-price** (hifiman store, any Magento): `css:span.price` takes the struck-through price (149 instead of 109). Use `[id^=product-price-]` / `.special-price .price`.
6. **Google Store AF_initDataCallback prices** (store.google.com; fitbit now redirects there) and `data-cy|data-test-id` price hooks (ouraring, peloton `base-price`).
7. **Platform API recipe for the Canadian Tire Corp banners** (canadiantire.ca, sportchek.ca): documented below; Akamai refuses a plain client, so it is a browser/extension-tier capture.

## Trust-gate / extractor false positives found (wrong prices that PASS the gate)

* **onepeloton.com/bike** -> USD 155 (layer `schemer:extractive_span_pointer`, sentence 'A Member rate of $155 will be applied'); real price 1,695 is on /shop/bike.
* **purple.com/mattresses/rejuvenate-collection** (collection page) -> USD 8,499, the 'Queen starting at' tile of one product.
* **hifiman store.hifiman.com** -> 149.0 (struck-through) instead of 109.0 (special price).
* **microsoft.com/en-in** -> 999 labelled USD (is INR); **world.taobao.com/item** -> 7818 labelled USD (is CNY), title truncated 'Dyson 戴森 A...'.
* **hydrow.com/products/rowers/hydrow-wave/** -> 2295 from the OutOfStock variant's JSON-LD while the page says 'From $1,995' (the Arc page agrees: 2295). Unknown which is current; I did not pin the Wave.
Cases where the gate refuses a REAL price: raymourflanigan (price 997.45 lost through the 3-decimal parse, see rule 4). No case found where the gate itself wrongly refused a correct number; refusals were upstream (parser).

## Safety log

* Total requests: 465 (max per store 10). Two stores (digitec.ch, galaxus.de) got 3 PDP requests answered by a /captcha redirect before stopping (my harness did not treat a redirect to /captcha as a block until I noticed); no store answered 403/429/503 more than twice (asics.com/in 2x403, bedbathandbeyond.com 2x403, canadiantire.ca 1x403 API test, sportchek.ca 1x403 API test, wacom.com 1x403 sitemap).
* 6 requests went to amazon.com / www.amazon.com because bookdepository.com redirected there and my first harness followed cross-site redirects for robots/sitemap URLs. I then restricted redirects to the same registrable site (same-site hops only; cross-site are recorded, not followed). One kill/restart of my own driver happened mid-store (boxlunch, ae.com): the request budget is counted from the probe log so no store exceeded 10.
* I killed only my own driver processes (matched by my scratchpad script path); no other agent's process was touched.

## Per-store blocks

### abebooks.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 8/10)
* evidence: 2 item pages (/first-edition/.../bd) have Product JSON-LD with the visible price; extractor returns USD 68.97 and 300.00 (both found in HTML). Old pins (/books/..., /art/...) were category/editorial pages; pages whose book is sold return 307 to /books/search/ and 'Item no longer available'.
* rule / API / next step: Pin item pages taken from the sitemap (sitemap.adhoc.*.xml.gz); filter out pages that 307 or say 'no longer available'.

### ae.com/aerie
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 7/10)
* evidence: ae.com/ca/en/p/... pages have Product JSON-LD, CAD 79.95 / 35.95 visible. Storefront served here is Canada (geo by IP/locale path), not US.
* rule / API / next step: Pin the /ca/en/ product URLs; for aerie use /ca/en/p/aerie/... slugs.

### barnesandnoble.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 8/10)
* evidence: /w/<slug>/<id>?ean=... pages carry Product JSON-LD (USD 30.00 visible). Old pins (/products/<ean>) are Shopify-style junk. /terms/product-recalls matched my loose 'add to cart' heuristic but is a policy page (not pinned).
* rule / API / next step: Pin /w/ pages from the sitemap.

### boxlunch.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 9/10)
* evidence: /product/<slug>/<id>.html Product JSON-LD + og:type product; USD 28.90 visible. Old pins were /shop/... category pages.
* rule / API / next step: Pin /product/ URLs.

### burrow.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 5/10)
* evidence: /products/<slug> Shopify-style PDPs, Product JSON-LD, USD 4541 / 404 visible. Old pins were marketing pages.
* rule / API / next step: Pin /products/ URLs.

### hottopic.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 6/10)
* evidence: /product/<slug>/<id>.html (same platform as BoxLunch), USD 24.90 / 23.90 visible. Old pins /shop/... were category pages.
* rule / API / next step: Pin /product/ URLs.

### hydrow.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 2/10)
* evidence: /products/rowers/hydrow-arc-rower/ JSON-LD price 2295 = visible 'From $2,295'. CAUTION: hydrow-wave page JSON-LD says 2295 (OutOfStock River Blue variant) while the visible text says 'From $1,995': not pinned. The extractor picks the structured price of the (sold-out) variant; it could be stale.
* rule / API / next step: Wave: when JSON-LD offer is OutOfStock and the page shows a different 'From $X', prefer visible text or leave unknown.

### marksandspencer.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 9/10)
* evidence: /<slug>/p/<id> pages with Product JSON-LD, GBP 75.00 visible. Old pins (/al/l/...) were category listings of the Albanian storefront.
* rule / API / next step: Pin /p/ URLs on the www.marksandspencer.com (UK) storefront.

### nuphy.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 2/10)
* evidence: Shopify /products/<handle>: USD 49.00 (Beat Boy) and 7.00 (GhostBar, a small accessory; all variants 7.0 in JSON-LD).

### wickes.co.uk
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 6/10)
* evidence: /<Slug>/p/<id> pages with Product JSON-LD: GBP 8.00 and 76.00 visible. Old pins /featured/... are landing pages.

### logitech.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 4/10)
* evidence: Registry pins were en-in pages: JSON-LD AggregateOffer lowPrice=0/highPrice=0 (India has no direct sales; the page shows no price) -> no price. The en-us locale of the same slugs is priced: /en-us/shop/p/ergo-m575s-wireless-trackball USD 49.99, /en-us/shop/p/mx-keypad USD 99.99, both numbers in the HTML.
* rule / API / next step: Pin the /en-us/ locale for logitech.com and logitechg.com; do not use en-in / ar-ae pins. Trust-gate note: lowPrice 0 is correctly ignored.

### logitechg.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 4/10)
* evidence: ar-ae pins show lowPrice 0 (not sold there). /en-us/shop/p/g502-hero-gaming-mouse USD 69.99 and /en-us/shop/p/g502-x-plus-wireless-lightforce USD 159.99 are priced from JSON-LD.
* rule / API / next step: Same as logitech.com: pin en-us.

### onepeloton.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 8/10)
* evidence: Real PDP is /shop/bike (the BuyAction target of the marketing page): css span[data-test-id=base-price] = USD 1,695, visible. DANGER: the marketing page /bike is priced by the extractor as USD 155 (layer schemer:extractive_span_pointer) from the sentence 'A Member rate of $155 will be applied' (a removal/delivery fee); the bike price on that page is $1,695. The old pin /build-a-running-routine is an article.
* rule / API / next step: Pin /shop/bike. Fix: an extractive/DOM price must not come from a sentence containing 'rate of', 'fee', 'applied', 'delivery'; a page whose JSON-LD Product has no offers but a BuyAction pointing at /shop/... is a landing page.

### purple.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 8/10)
* evidence: /pillows/harmony: JSON-LD Product USD 194 (list 229); /seat-cushions/ultimate: USD 135 (list 159); both numbers are in the HTML. DANGER: /mattresses/rejuvenate-collection ('Shop Luxe Collection') is a collection page; the extractor returns USD 8,499 (the 'Queen starting at $8499' tile of ONE mattress; layer css div.clearfix.text-formatted.field p). /mattresses/essential: extractor None (correct). /blog/* matched the add-to-cart text in my loose verifier but is an article.
* rule / API / next step: Pin /pillows/<slug> and /seat-cushions/<slug>. Gate: treat a slug ending in '-collection' or a title 'Shop ... Collection' as a listing (trust.is_listing_url).

### zivame.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 10/10)
* evidence: Product pages are flat /<slug>.html (sitemap_1.xml, 45,000 URLs). The two sampled were out of stock but priced from JSON-LD: INR 599 and INR 1,375 (titles also state 'at Rs.599' / 'Rs.1375'). Old pins were promo pages (buy-2-bralettes-for-1799.html) and a CDN gif.
* rule / API / next step: Pin sitemap_1.xml product URLs; prefer in-stock ones.

### lenovo.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 5/10)
* evidence: Registry pins were /dz/fr/ (Algeria) where JSON-LD offers.price=0 (no e-commerce): unpriceable by design. /us/en/p/accessories-and-software/cases-and-bags/backpacks/gx41t08941 has Product JSON-LD USD 95.99 (in the HTML). Sitemap: /sitemap-auto/089-intsitemap-us-en.xml (9,629 URLs). One us/en laptop URL answered 301 (not followed, budget).
* rule / API / next step: Pin us/en PDPs; ignore locales whose JSON-LD price is 0.

### lenovo.com/in
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 9/10)
* evidence: Registry pins were /dz/fr/ again (wrong storefront). /in/en/p/laptops/legion-laptops/legion-pro-series/legion-pro-7i-gen-10-16-inch-intel/83f500q4in: JSON-LD INR 405,991 (= meta productpromotionprice; productprice/list 665,891). /in/en/.../thinkpad-e14-gen-5.../len101t0064 has offers.price 0 (not sold online): no price, correct.
* rule / API / next step: Pin the /in/en/ legion-pro-7i URL; sitemap /sitemap-auto/037-intsitemap-in-en.xml (6,000 URLs, 843 PDPs).

### castorama.fr
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 10/10)
* evidence: Old pins were /vos-projets articles. Product pages are '<slug>/<ean>_CAFR.prd' (fstrz/sm/sitemap-prd.xml, 50,000 URLs in file 1; 7.3 MB). Sampled vase-stella...: JSON-LD EUR 45.90, visible '45,90 EUR'.
* rule / API / next step: Discovery: use fstrz/sm/sitemap-prd*.xml (not sitemap-autre.xml).

### eprice.it
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 3/10)
* evidence: The /pr/<slug> pins are listing pages (ep_prodListing tiles). Product pages are '/<Name>/d-<sku>': .../XEROX-106R02758-Toner-Originale-Giallo-per-Phaser-6020/d-7398478 has Product JSON-LD, EUR 87.04 visible, extractor OK (div.ep_buyBox).
* rule / API / next step: Pin /d-<sku> pages; reject /pr/ and /sa/ (listing).

### indiamart.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 8/10)
* evidence: Registry pins are dir.indiamart.com/impcat/* (category directories). Product pages are www.indiamart.com/proddetail/<slug>-<id>.html with Product JSON-LD + og:type=product: INR 125,000 and INR 22,500 (both also in the page title). Links found on the impcat page.
* rule / API / next step: Pin /proddetail/ URLs taken from impcat pages; /impcat/ is a listing.

### creative.com
* class: **PRICED_BY_EXISTING_EXTRACTOR**  (requests used: 7/10)
* evidence: asia.creative.com pages carry <meta itemprop=currency SGD> but NO price (dataLayer items empty). us.creative.com/p/speakers/creative-xf1 shows <div class=product-price itemprop=price>$179.99</div>: extractor USD 179.99 (css #productBuyApp div).
* rule / API / next step: Pin the us.creative.com host (the registry host asia.creative.com shows no price).

### microsoft.com
* class: **EXTRACTOR_GAP**  (requests used: 9/10)
* evidence: en-in Xbox gift card page: JSON-LD AggregateOffer priceCurrency=INR, lowPrice 999, sub-offers {currency:'INR', price:...}. The extractor returns 999.0 labelled USD (wrong currency; passes the gate as PAGE_STRUCTURED). Cause: jsonld_extractor._parse_product_node flattens AggregateOffer.offers and reads only off.get('priceCurrency'); the sub-offers use the key 'currency' and the parent's priceCurrency is dropped, so it falls back to the domain default (microsoft.com -> USD).
* rule / API / next step: In _parse_product_node: when flattening offers['offers'], inherit offers.get('priceCurrency'); also accept off.get('currency'). Generalises to every AggregateOffer-with-sub-offers site.

### raymourflanigan.com
* class: **EXTRACTOR_GAP**  (requests used: 2/10)
* evidence: PDP JSON-LD Offer price '997.450' USD (visible $997.45, availability BackOrder). Extractor returns None: parse_numeric_price hands the string to price-parser, which reads '997.450' as 997,450 (thousand separator); the 1000x value is then rejected by the ceiling gate.
* rule / API / next step: Skip the price-parser arbiter when source_type is structured (jsonld/microdata/meta) and the string matches ^\d+(\.\d+)?$: schema.org requires '.' as the decimal point. Generalises to any site emitting 3-decimal JSON-LD prices.

### store.google.com
* class: **EXTRACTOR_GAP**  (requests used: 3/10)
* evidence: PDP has no Product JSON-LD. The price is inside AF_initDataCallback blocks as [null,"14,99 EUR"] (the pair appears twice per product) and, when not lazy-loaded, in <div data-test=price-and-cta> ('14,99 EUR'). Seen on 3 pages (14,99 / 17,99 / 48,99 EUR, at/de locale). Extractor returns None on all three.
* rule / API / next step: Rule: in the ds:N callback whose request contains ["Price",null,[null,null,["<url product slug>"]]], take the first string matching amount+currency symbol; fallback text of [data-test=price-and-cta]. Generalises to every store.google.com locale (fitbit now redirects here).

### hifiman.com
* class: **EXTRACTOR_GAP**  (requests used: 4/10)
* evidence: hifiman.com/products/* is a brand page (Product JSON-LD without offers, buttons to store.hifiman.com / Amazon / eBay): no price. The shop is store.hifiman.com (Magento 1): /index.php/he400se.html shows Regular Price $149.00 (struck) and Special Price $109.00 (<span id=product-price-702>). The extractor returns 149.0 (css:span.price = the FIRST .price, the old price): a WRONG price that passes the gate. edition-xs: regular $499, special $209, same error.
* rule / API / next step: Rule for Magento 1/2: selling price = [id^=product-price-] (or p.special-price .price / [data-price-type=finalPrice]); never take span.price inside p.old-price / .regular-price when a special-price exists. Generalises to all Magento stores. Pin store.hifiman.com/index.php/<slug>.html once the rule is in.

### ouraring.com
* class: **EXTRACTOR_GAP**  (requests used: 6/10)
* evidence: /store/accessories/oura-ring-4-charger (Next.js, no JSON-LD): <span data-cy=product-detail-price>$59</span> in the product options panel, h1 'Oura Ring 4 Charger', 'Add to Cart' present. Extractor returns None. /store/rings/oura-ring-5 307-redirects to /store (not sold yet).
* rule / API / next step: Rule: span[data-cy=product-detail-price] (generally an element whose data-cy/data-test(-id)/data-testid ends in 'price' inside the buy box).

### world.taobao.com
* class: **EXTRACTOR_GAP**  (requests used: 9/10)
* evidence: world.taobao.com/item/<opaque-id>.htm is server-rendered: '¥ 7818.00' (css .price), og:type=product, title truncated 'Dyson ... A...', login nag. Extractor returns 7818 labelled USD: wrong currency (the yuan sign is ignored, .com -> USD) and a truncated title. /dianpu/<id>.htm shop pages list items with prices (listings, not product pages).
* rule / API / next step: Currency: map the yen/yuan sign on taobao/tmall hosts to CNY; reject truncated titles ending in '...'.

### canadiantire.ca
* class: **JS_ONLY**  (requests used: 3/10)
* evidence: /en/pdp/*.html returns a template shell (title 'General PDP Template', 416 KB, no product JSON-LD, no price). The page's own script calls {apimDomain=https://www.canadiantire.ca/api}/v1/product/api/v2/product/productFamily/<code>?baseStoreId=CTR&lang=en_CA&storeId=<preferred store>[&light=true] with headers Ocp-Apim-Subscription-Key (public key embedded in the page, c01ef3612328420c9f5cd9277e815a0e), baseSiteId=CTR, bannerid=CTR, service-version=v1, service-client=ctr/web, x-web-host. Also /v1/product/api/v1/product-families/:code/pricing. I tested ONE call (productFamily/3993772p) with a normal Chrome-identity client: 403 'Access Denied' from Akamai (errors.edgesuite.net). JSON path of the price: not observed.
* rule / API / next step: API pattern above; it needs Akamai sensor cookies (_abck) from a real browser session, so no plain-HTTP recipe; capture the response with a browser tier or the extension. Same shell on sportchek.ca.

### sportchek.ca
* class: **JS_ONLY**  (requests used: 3/10)
* evidence: Same 'General PDP Template' shell as Canadian Tire (same platform and subscription key, baseSiteId=SC, apimDomain https://www.sportchek.ca/api). One API test call: 403 Access Denied (Akamai).
* rule / API / next step: See canadiantire.ca; one recipe covers the Canadian Tire Corporation banners.

### naturesbasket.co.in
* class: **JS_ONLY**  (requests used: 8/10)
* evidence: Next.js app; /product-detail?id=PRD... pages are a generic shell (title 'Nature's Basket - Gourmet Grocery...') with an 'Oops... Products Not Found' placeholder (needs a delivery pincode/store). No product API URL in the HTML or inline config; the sitemap lists only 10 static pages.
* rule / API / next step: API not found; the catalogue is pincode-dependent, so it also behaves as a location gate.

### fastenal.com
* class: **JS_ONLY**  (requests used: 5/10)
* evidence: /product/<category> and /product/all return a 5.7 KB shell (webpack runtime, Akamai Boomerang). No inline data or API URL; the API lives in lazily loaded chunks (container/static/ecom-<n>.bundle.js). The main bundle I fetched (10 KB) only holds the chunk map. Old pins are category pages, never PDPs.
* rule / API / next step: API not found within the budget. Capture the XHR with the browser tier (Scout captured_responses).

### footasylum.com
* class: **JS_ONLY**  (requests used: 9/10)
* evidence: Server HTML has the menu but listing pages (/mens/mens-footwear/trainers/, /brands/asics/asics-gel-1130/) contain no product links or prices (client-rendered tiles); no PDP URL could be discovered in 9 requests. Old pins (/mens/mens-accessories/product-care/) are category pages that match 'add to cart' text in my loose verifier. No sitemap (robots empty, sitemap.xml 404).
* rule / API / next step: Discovery needs an XHR capture of the listing, or archive_discovery.

### hoeffner.de
* class: **JS_ONLY**  (requests used: 7/10)
* evidence: Home and landing pages are a React shell (2.0/static/js bundles; no product links or prices in the HTML). robots.txt is 210 B, sitemap.xml 404. Old pins are teaser landing pages.
* rule / API / next step: API not found (budget); needs XHR capture.

### vivo.com/in
* class: **JS_ONLY**  (requests used: 10/10)
* evidence: vivo.com/in/products/<model> are brand pages (Nuxt payload has marketPrice/promotionPrice keys with null values; button 'Buy now'). Prices live on the store subdomain shop.vivo.com/in/ (home fetched: 432 KB, 32 price tokens, product tiles). Shop product URLs were not fetched (budget).
* rule / API / next step: Pin shop.vivo.com/in/<product> pages instead of the brand pages; unverified whether the extractor prices them.

### shopee.co.th
* class: **JS_ONLY**  (requests used: 4/10)
* evidence: /product/<shopid>/<itemid>/ is a 162 KB shell (title empty, 'antifraud' scripts, window.__shopee config). Shopee's item API needs signed anti-bot headers; no price in the HTML. The same shell is returned for robots/sitemap paths (SPA fallback).
* rule / API / next step: No public recipe; leave to the extension.

### sony.com
* class: **JS_ONLY**  (requests used: 9/10)
* evidence: Registry pins are /ar-ae/ and en-dz article pages. The AEM pages carry window.aemConfig.pricebuyendpoints { displayPrice:'false', noPriceAvailable:..., getPriceAndBuyUrl:'/bin/pricebuy.json', method POST }: the AE storefront is configured with displayPrice=false (no price anywhere); price-enabled locales get their prices from POST /bin/pricebuy.json. Not tested (the one remaining request would have been a guessed payload).
* rule / API / next step: For locales with displayPrice=true: POST https://www.sony.com/bin/pricebuy.json (payload = SKUs from data-sku-info). Unverified.

### asics.com/in
* class: **WALLED**  (requests used: 7/10)
* evidence: Sitemap and robots are reachable, but two PDP requests (/at/de-at/.../p/<sku>.html) returned 403 (631/611-byte Akamai deny). Stopped per rule. The /in storefront itself was not reached (only the de-at sitemap was sampled).

### bedbathandbeyond.com
* class: **WALLED**  (requests used: 6/10)
* evidence: robots/sitemaps reachable; two /c/ URLs from the taxonomy (refinements) sitemap returned 403 (606/590 B). Stopped. NOTE: the two sampled URLs were category pages, not PDPs.
* rule / API / next step: Try a product sitemap in a later run.

### bestbuy.com
* class: **WALLED**  (requests used: 6/10)
* evidence: Both PDP requests died with 'curl: (92) HTTP/2 stream reset INTERNAL_ERROR' (Akamai); robots.txt and a sitemap load, / returns a 7 KB page. Stopped after two.
* rule / API / next step: Best Buy has the L0A priceBlocks resolver in the project; no new rule from here.

### digitec.ch
* class: **WALLED**  (requests used: 9/10)
* evidence: Product pages 302 -> /captcha (3 times; my harness did not count a redirect to /captcha as a block, so one request more than the two-strike rule was spent). producttype listing pages (/de/s1/producttype/...) load 200 but are listings. Same platform as galaxus.de.

### galaxus.de
* class: **WALLED**  (requests used: 9/10)
* evidence: Same as digitec.ch: PDP 302 -> /captcha (3 times), listing pages 200.

### udaan.com
* class: **WALLED**  (requests used: 7/10)
* evidence: B2B marketplace: every page returns the login/landing shell (title 'Udaan - B2B Buying for Retailers'); the sitemap index lists only static pages (_login, brand-explore, home-explore...). Prices require login.
* rule / API / next step: Login wall; not scrapable publicly.

### brooksbrothers.com
* class: **GEO_GATE**  (requests used: 6/10)
* evidence: Every request to brooksbrothers.com (PDP, robots, sitemap, /) answers 302 -> https://www.brooksbrothers.in/ from this Indian IP. Not followed (different registrable domain).
* rule / API / next step: A US egress or the extension is needed.

### dmm.com
* class: **GEO_GATE**  (requests used: 9/10)
* evidence: book.dmm.com/* answers 302 -> accounts.dmm.com/service/login/password (age/login gate). robots.txt and sitemap load; product, photo and ranking pages all redirect to login.
* rule / API / next step: Needs the age-check cookie / Japanese session.

### klipsch.com
* class: **GEO_GATE**  (requests used: 10/10)
* evidence: www.klipsch.com/products/* 302 -> /intl/products/* (international catalog). The intl PDP (new-york-party-speaker) has Product JSON-LD but no offers and no add-to-cart: no price. The US catalog is selected by IP.
* rule / API / next step: US egress or cookie needed.

### rode.com
* class: **GEO_GATE**  (requests used: 8/10)
* evidence: All pages 302 -> /en-int (international site); the sampled /en-int home shows no prices or add-to-cart (sitemap.xml 404). Three of the eight requests were spent on redirects.
* rule / API / next step: Region selector; the US store (/en-us) was not reachable by redirect.

### ugreen.com
* class: **GEO_GATE**  (requests used: 8/10)
* evidence: Shopify multi-market. /it-it/products/it-55316 (og + Shopify productVariants) shows EUR 0,00 for every variant (market not selling); eu.ugreen.com 302; /es-es/products/ca-... 404. The root /products.json lists AE-market handles (ae-25423 price 16.00, ae-75702 price 42.00; currency not stated) but /products/ae-25423 is 404 on www. Prices unverifiable.
* rule / API / next step: Use a market where prices are set; /products.json plus the shop currency once a host is chosen.

### fiio.com
* class: **NO_SHOP**  (requests used: 6/10)
* evidence: Product pages (/btr52021, /utws52025) have no price; buy buttons point to aliexpress.com / amazon.com. No JSON-LD offers.

### focal.com
* class: **NO_SHOP**  (requests used: 8/10)
* evidence: /fr/produits/* spec pages: no price, no cart (hi-fi brand site, dealers only).

### fujifilm.com
* class: **NO_SHOP**  (requests used: 10/10)
* evidence: ae/en business pages (inkjet, projectors, cine lenses): no prices or cart. 10/10 requests spent.

### kohinoorindia.co.in
* class: **NO_SHOP**  (requests used: 7/10)
* evidence: /product-detail/* pages have Product JSON-LD without offers; buy links go to Zepto, BigBasket, Amazon, Instamart.

### moondroplab.com
* class: **NO_SHOP**  (requests used: 9/10)
* evidence: Webflow product pages: 'where to buy' (Amazon etc.), empty Webflow commerce collection ('No items found'), no price.

### nikon.com
* class: **NO_SHOP**  (requests used: 5/10)
* evidence: Global corporate site (news, museum, sustainability); no store. Nikon sells through regional sites.

### noctua.at
* class: **NO_SHOP**  (requests used: 3/10)
* evidence: Next.js product pages: 'Purchase directly from us through Amazon' regional buttons; no price in the HTML or RSC payload.

### onkyo.com
* class: **NO_SHOP**  (requests used: 9/10)
* evidence: onkyo.com redirects to /intl/ (brand/support/registration pages); no store. 9/10 requests were spent on redirect loops.

### usa.yamaha.com
* class: **NO_SHOP**  (requests used: 9/10)
* evidence: Product, specs and app pages without prices (Yamaha USA lists dealers). The old pins also include a Google verification file.

### wacom.com
* class: **NO_SHOP**  (requests used: 9/10)
* evidence: wacom.com/en-in/products/* pages: no price; store links go to store.wacom.co.in (another registrable domain). sitemap.xml answered 403 once.

### leica-camera.com
* class: **NO_SHOP**  (requests used: 10/10)
* evidence: UNVERIFIED: pins are Leica store-locator/dealer/gallery pages (no price) and the 10-request budget went on them and on sitemap pages (sitemap.xml?page=N lists locale roots first). The site embeds a commercetools shop config, so e-commerce pages exist; none were fetched.
* rule / API / next step: Next run: pick /en-int/photography/... PDPs from a later sitemap page.

### bookdepository.com
* class: **DEAD**  (requests used: 9/10)
* evidence: 301 -> amazon.com/books for every URL (closed). NOTE: before I restricted redirects to the same registrable site, 6 requests went to amazon.com / www.amazon.com through this redirect chain.
* rule / API / next step: Remove from the registry.

### chainreactioncycles.com
* class: **DEAD**  (requests used: 3/10)
* evidence: 301/302 -> www.evanscycles.com for /, robots and sitemap.
* rule / API / next step: Remove / alias to evanscycles.com.

### crucial.com
* class: **DEAD**  (requests used: 9/10)
* evidence: robots/sitemap load but every sampled /upgrades/... URL returns 404 (169 KB not-found page); the consumer storefront is closed.

### eastdane.com
* class: **DEAD**  (requests used: 6/10)
* evidence: 302 -> www.shopbop.com/... ?wasEastdane=true (merged).
* rule / API / next step: Remove / alias to shopbop.com.

### fitbit.com
* class: **DEAD**  (requests used: 8/10)
* evidence: 301 -> store.google.com/category/watches_trackers?utm_source=fitbit_redirect (product pages moved to the Google Store). robots.txt 200.
* rule / API / next step: Use store.google.com pins (see its EXTRACTOR_GAP rule).

### greateasternretail.com
* class: **DEAD**  (requests used: 9/10)
* evidence: sitemap.xml loads but every product page returns HTTP 500 (7 of 7 sampled).

### joann.com
* class: **DEAD**  (requests used: 6/10)
* evidence: 301 -> www.michaels.com/lp/welcome-joann (closed, folded into Michaels).

### skinstore.com
* class: **DEAD**  (requests used: 6/10)
* evidence: Every URL 301 -> www.dermstore.com/c/skinstore/ (merged).
* rule / API / next step: Remove / alias to dermstore.com.

### tessuti.co.uk
* class: **DEAD**  (requests used: 4/10)
* evidence: 301 -> www.flannels.com (merged).

### sangeethamobiles.com
* class: **DEAD**  (requests used: 6/10)
* evidence: 301 -> www.sangeetha.com:443/<same path> (the brand moved domain; product-details/<slug>/<id> paths kept). Not followed: sangeetha.com is another registry domain.
* rule / API / next step: Alias the registry entry to sangeetha.com.
