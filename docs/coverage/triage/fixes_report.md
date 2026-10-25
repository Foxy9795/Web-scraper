# Engineering fixes report (2026-10-19)

Nothing was committed or pushed. No request was made to any store: every check ran on saved pages (`backend/*.jsonl.html/`, `docs/coverage/triage/*.html`) and
recorded fixtures. No CAPTCHA solving, proxy/IP rotation, wall bypass or challenge-cookie reuse was added.

## Per item

### 1. Extension port / backend address: DONE
* `extension/queue_logic.js`: `DEFAULT_BACKEND_URL = http://127.0.0.1:8010`, `normalizeBackendUrl()` (http only, host `127.0.0.1` or `localhost`, port 8010, no
  credentials/path/query). `background.js` reads `ph_backend_url` from `chrome.storage.local` (falls back to the default), and the service-worker origin check and
  `ALLOWED_PATHS` compare against that address. `popup.html/js` has a "PriceHound address" field (validated on change) and posts to it; the error text names the address.
* `manifest.json` host_permissions: 127.0.0.1 and localhost on 8010 (a port outside those cannot be granted, so the popup refuses it).
* `owner_browser_queue.py export --db` now defaults to the app database: `settings.DATABASE_URL` (sqlite path, relative paths resolved against `backend/`), then
  `<DATA_DIR>/pricehound.db`; if neither exists it exits with a message naming both paths and `--db`. The printed database path is shown.
* Note: the app task sets `PRICEHOUND_DATA_DIR=backend/data_app` but no `DATABASE_URL`, so today the default resolves to `backend/pricehound.db`. If the app's real
  database is elsewhere, set `DATABASE_URL` for the script or pass `--db`.

### 2. BarkBox classifier anomaly: DONE (cause found, fixed narrowly)
Replay of the saved 670 KB / 698 KB pages (offline) showed three independent false positives, all firing on tokens inside a large page that carries valid Product JSON-LD with an offer:
1. `LOGIN_WALL`: `LOGIN_WALL_PATTERNS[1]` matched `auth0` in a `data-auth0-domain` attribute, at HTTP 200, with no size guard.
2. `CAPTCHA_CHALLENGE` at 403 (and the 503 branch): `GENERIC_CAPTCHA` matched the field names `g-recaptcha-response`/`h-captcha-response` in a form helper script; the existing rich-page guard covered 200-class only.
3. `cascade._read` (L4): `status >= 400` discarded any browser-tool result, even a complete rendered product page (→ `MISSING_DOM_SELECTOR` in batch 2; `CAPTCHA_TRIGGERED` in phase 1 through `remember_block`).
`cascade_helpers.is_challenge_page` (status-less) and the L4 "tier fully challenged" count were NOT false positives on this page (they return False); they are unchanged apart from the title rule below.

Fix: `page_type.has_priced_product_jsonld` (Product/ProductGroup with an offer whose price > 0) and `response_classifier.is_rich_priced_product_page` (> 25 000 chars, priced
Product JSON-LD, no explicit challenge title, no active Turnstile marker). When true, the classifier does not return LOGIN_WALL / CAPTCHA_CHALLENGE / SOFT_BLOCK at any
status (503 stays a server error). `cascade_helpers.rendered_product_despite_status` keeps such a body in `_read` for 403/503 only (other 4xx stay discarded); the existing
redirect check and trust gate still decide whose product it is. HTTP tiers are untouched (a 403 there is still a refusal).
`is_challenge_page` also had a size limit (< 60 000 chars) on the "human verification" title rule, so newegg's 100 KB "Are you a human?" page was not recognised: the title rule now applies at any size unless the page has priced Product JSON-LD.

What the BarkBox page really is: its canonical is `bark.co/pages/join-superchewer-fext-ff` (a landing page, "Free extra toys for a year ... Super Chewer subscription", $29), not the requested
`/products/1-month-bright`. After the fix it is no longer a wall, but it still must not be credited as that product (the browser tool's final-URL redirect check rejects it;
`extract_from_rendered_html` alone WOULD accept the $29 because the trust gate has no title/slug identity here: worth a follow-up). barkbox.com should become a plain gap, not a wall.

Would other saved pages flip? Swept all 1 594 saved pages (offline): 43 are large pages with priced Product JSON-LD. Only barkbox.com (5 pages) and one jbl.com page were recorded with a
wall failure (jbl.com is already counted working, STRUCTURED_OK). The other 37 were recorded `MISSING_DOM_SELECTOR` (boxlunch, hottopic, manyavar, mediaexpert.pl, namshi, notino.de,
purplle, raymourflanigan): not walls, so they do not flip, but they are real pages with priced Product JSON-LD that produced no price: a separate extractor / trust-gate question.
Real challenge pages stay walls: tests cover recorded torrid (DataDome), hoka, net-a-porter, adorama pages at 200 and 403, and a synthetic "Just a moment" page that prints a price.

### 3. Extension coverage queue: DONE (browser behaviour not exercised in a real Chrome)
* Backend: `app/services/coverage_queue.py` (failing stores from the latest measured rows, `pinned_pages.json` merged at read time with `triage/disk_pins.json` and any extra file; OUT_OF_STOCK rule below);
  `GET /api/v1/extension/coverage-queue?limit=` (same auth as `/extension/due`), pinned product pages only (a home page proves nothing), one page per store. `owner_browser_queue.py` imports the same module.
* Extension: path added to `ALLOWED_PATHS`; popup button "Open the stores that still fail" starts `runQueue` with source `coverage` (pages interleaved so each store is opened once before any second page; existing 15 s / 60 s per host gaps).
  On a challenge the tab is left open and foregrounded for the person, only that host is skipped (`challenge_skipped` for its other URLs), the rest continues; at the end the queue waits up to 10 min, re-reading those tabs
  and ingesting one only after the person cleared it and `looksLikeChallenge` is false (a closed tab is dropped). Nothing clicks, solves or automates anything.
* Per-URL reasons (`ingested`, `challenge`, `challenge_skipped`, `no_price`, `not_product_page`, `not_openable`, `unreachable`) are stored in `ph_queue.results` and listed in the popup (text nodes only). The ingest endpoint now returns `reason` (`not_product_page` / `no_price`) on a failed ingest.
* Not verified: the real service-worker/tab flow (needs a Chrome run, `extension/tests/e2e_browser.py` stub was moved to port 8010 but not run here).

### 4. Auto-capture timing: DONE
`content.js`: `hasPriceSignal()` / `waitForPriceSignal()` (polls for price meta, itemprop, or priced Product JSON-LD up to ~5 s); `maybeAutoCapture` and `refreshFromThisPage` wait, send, and write the seen-time ONLY when the ingest answered `success`
(`stampSeen`). A failed or empty first read no longer locks a page out for 6 h / 30 min. Tests in `extension/tests/content.test.js` (page whose price appears after the first lookups, page that never gets one, failed-then-successful visit, tracked-page refresh).

### 5. Harness labels / OUT_OF_STOCK / manifest hosts: DONE
* `app/scraper/wall_pages.py::wall_page_reason` (reuses `_HUMAN_CHECK_TITLE`, `interstitial_wall`, the response classifier and the wall fingerprinter; adds maintenance/closed notices, short block notices, Akamai bot-manager shells; never fires on a page with product evidence).
  `measure_store_coverage.wall_failure_for_page` turns such a page's failure into `CAPTCHA_TRIGGERED`/`WAF_CHALLENGE_BLOCKED` (so the store is BLOCKED) and records `wall_page`. `analyze_overnight.py` applies it to older rows through the saved HTML.
* Relabelled from the saved pages (10 of the 16): bstn.com, coolblue.be, digitec.ch, fnac.com (maintenance), galaxus.ch, galaxus.de, newegg.com, nordstrom.com, pichau.com.br (maintenance), torrid.com.
  NOT relabelled, because the saved page is not a wall: mediaexpert.pl (real category pages, 1.4 MB: a page-selection problem), bedbathandbeyond.com (real shop landing page), alza.cz (the pinned page is a pdf.alza.cz asset, nothing saved), overstock.com (nothing saved; a `mi.` tracking host), worten.pt (no row; the registry has worten.es, measured "real page, no price").
  Effect on `analyze_overnight.py`: "walled" now 62 (the 2026-10-18 note counted 53 on the older labels; 10 stores relabelled here), "real page read, no price" 35.
* `owner_browser_queue.py` / `coverage_queue.is_working`: OUT_OF_STOCK counts as working only if a page row is a named product on a genuine product address; the export prints the number counted and the number not counted separately. (`analyze_overnight.py` still counts all OUT_OF_STOCK as clean: it was left alone.)
* Extension manifest: `build_extension.py manifest` now also adds the hosts in `coverage_queue.ALIASES` that are not under an already-listed domain: `marshall.com` and `asics.co.in` added (916 patterns). `shop.mango.com`/`shop.panasonic.com` were already covered.

### 6. Platform readers: DONE (offline-tested; one fixture is documented-shape, not recorded)
`app/scraper/platform_apis_extra.py`, registered in the cascade right after L2B:
* Shopify `.js` on the store's own `<shop>.myshopify.com` host, where the shop is the one the store's own page declares (`Shopify.shop = "..."`; two different declarations → None). Same parser and rules as L2B (identity handle, minor units, currency from the same host's `cart.js`, stock only from `available`); redirects are not followed and a non-200 answer marks the host absent for an hour.
* VTEX catalog `/api/catalog_system/pub/products/search` on the store's own host (`?fq=productId:` / `skuId:` when an id is known, else the documented `/search/<slug>/p` form), and `<account>.vtexcommercestable.com.br` only when the store's own page states that account. Identity = response `linkText` equals the URL slug (or productId equals the searched id); currency only from the store's own `/api/segments`; stock only from `AvailableQuantity` / `IsAvailable`; sold-out → no price; any doubt → None.
* Honest limits: no VTEX store was ever recorded in this repo, so the VTEX fixture (`tests/fixtures/official_api/vtex_catalog_search_documented_shape.json`) is built from VTEX's documented response shape with invented values, and the `fq=` / `/api/segments` shapes are from documentation, not verified against a live store. The Shopify parts use the recorded `shopify_cc_moonrise.js.json` and a recorded ugreen.com page. A myshopify host usually redirects to the public domain (treated as absent), so expect few wins; the first real run will show.

### 7. Pins from disk: DONE
`scripts/disk_pins.py` (offline): sources `archive_candidates.json`, `agent_*_pins.json`, `triage/walled_pdp_candidates.json`, `triage/*pins*.json`; per failing store removes already-tried/pinned addresses, strips tracking parameters (srsltid, utm_*, emid, matt_*, ...), upgrades http→https, keeps the store's own host/market only, drops gift cards, locators, help/editorial/listing sections, filtered listings, sub-sites (`eg.jumia.com`, `japan.mango.com`), truncated and short-number addresses,
then `choose_candidates` + `is_genuine_product_pdp_url`. Output: `docs/coverage/triage/disk_pins.json` (16 stores, 39 addresses) and `disk_pins_report.md` (per store: chosen and dropped with reasons). `pinned_pages.json` was NOT touched.
Advisor candidates: backcountry (zamberlan-aspen-gtx-rr…, +2), cyberport (the Acer Aspire 16 PDP; gift-card variants dropped), coolblue.nl (/product/935827/…, +2), ssense (2, old-style archive addresses), flightclub (2), overclockers (3), centrecom (3; an `onlineinvoices` link dropped), rh.com (3).
Caveat: archive addresses can be years old (ssense, neimanmarcus use pre-2020 shapes) and may be delisted: the person's browser will tell. `docs/coverage/owner_browser_queue.html` was regenerated with `--extra-pins` (81 failing stores, 51 with a product page).
The extension's coverage-queue endpoint reads `disk_pins.json` too (a vetted-but-untried page, in the person's own browser).

## Tests added / results
* Python: `tests/test_extension_coverage_queue.py` (6), `tests/test_wall_misclassification.py` (24, recorded pages in `tests/fixtures/html/walls/*.gz`), `tests/test_platform_apis_extra.py` (14), `tests/test_disk_pins.py` (20); `tests/test_extension_manifest.py` updated (host list) + 1 new test.
* Node: `extension/tests/queue_logic.test.js` +4, `extension/tests/content.test.js` +4 (and the host list assertion).
* Full backend suite (`pytest tests -q -p no:cacheprovider --deselect ...javascript_rendered_price`, 9 min, nothing else running): **1593 passed, 1 failed, 1 deselected**. The one failure was my new
  `test_scrape_one_records_the_wall_it_read`: it passed alone but failed in the full run, most likely because the `LAST_SEEN_PAGE` context variable carried a page over from an earlier test (the fake cascade never reset it).
  I made the test reset it and re-ran `test_wall_misclassification.py` + `test_coverage_harness.py` (138 passed) but did NOT repeat the full 9-minute run, so the full-suite pass after that one-line test fix is unconfirmed.
* `ruff check .`: clean. `node --test extension/tests/content.test.js`: 14 passed; `queue_logic.test.js`: 8 passed.

## Files changed (mine)
backend: `app/api/extension.py`, `app/scraper/{cascade.py, cascade_helpers.py, page_type.py, response_classifier.py}`, new `app/scraper/{wall_pages.py, platform_apis_extra.py}`, new `app/services/coverage_queue.py`,
`scripts/{owner_browser_queue.py, measure_store_coverage.py, analyze_overnight.py}`, new `scripts/disk_pins.py`, tests and fixtures listed above.
extension: `background.js, popup.html, popup.js, content.js, queue_logic.js, manifest.json` (regenerated), `tools/build_extension.py`, tests, README/TESTING (port text).
docs: this report, `triage/disk_pins.json`, `triage/disk_pins_report.md`, regenerated `owner_browser_queue.html`, two bullets in `CLAUDE.md`.
(The working tree also holds other sessions' uncommitted changes — `store_registry.py`, `official_api_resolvers.py`, `stores/*`, `pinned_pages.json`, ... — not touched here.)

## Deliberately not done (would be wall bypass or out of scope)
* No automatic click/solve/wait-out of a challenge in the extension: the tab is handed to the person and read again only after they cleared it.
* No retry of walled stores from the server, no proxy/IP change, no reuse of clearance cookies, no live probing to confirm the VTEX/myshopify endpoints.
* Did not widen HTTP-tier status handling (a 403 from a plain HTTP tier is still a refusal even if its body looks like a page).
* Did not fix `extract_from_rendered_html` accepting a landing page's price for a different product slug (BarkBox) — flagged for a follow-up.
