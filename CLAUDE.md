# PriceHound — Project Guide for Claude

Self-hosted multi-store price tracker. Backend: FastAPI + async SQLAlchemy 2 (SQLite WAL, Postgres optional).
Frontend: Next.js 16 App Router (React 19). Extra: Manifest V3 browser extension, PyWebView desktop shell, docker-compose.
Start with [`README.md`](README.md); the history of how this tree was built is in [`FINDINGS.md`](FINDINGS.md).

## Commands

```bash
cd backend && pytest tests/            # 1243 tests (1 skipped without a Brotli decoder), all passing (about 4 min; needs Chromium for the browser/end-to-end tests: python scripts/install_browsers.py)
cd backend && ruff check .             # defect-only rules (ruff.toml); must stay green
cd backend && python verify_rule1_deps.py
cd frontend && npx tsc --noEmit && npm run build
```

## Things that are easy to get wrong (all have regression tests)

* **Auth** — `get_current_user` returns the local *guest* (admin) only when `settings.guest_access_enabled`
  (development and not disabled). Never reintroduce an unconditional admin fallback or a known default password.
  Use `require_admin_user` for admin-only routes, `get_current_user_or_api_key` for extension/script traffic.
* **SSRF** — any URL a user can influence must pass `is_safe_url_host` / `is_safe_url_host_async`
  (`services/image_resolver.py`). `ScraperCascade.scrape()` and `fetch_html()` already do; httpx clients that follow
  redirects must use `event_hooks=_SSRF_GUARD_HOOKS`; curl_cffi must not follow redirects blindly.
* **Config** — `.env` is only visible to pydantic-settings, never to `os.getenv`. A setting documented under a
  `PRICEHOUND_*` name needs `validation_alias=AliasChoices(...)` on its field (see `core/config.py`).
* **Runtime state** — write files through `settings.data_path()/data_file()` (→ `PRICEHOUND_DATA_DIR`), never next
  to the code. Tests redirect that directory; a test that leaves files in the source tree is a bug.
* **Price integrity** — a reading that jumps outside 0.15×–6× of the last price is held until a second consistent
  reading confirms it (`services/price_sanity.py`); flagged rows are excluded from lows/highs/forecasts.
* **ScraperCascade contract** — `scrape(url)` returns `(ScrapedData | None, layer_name)`, *not* HTML. Use
  `fetch_html(url)` for raw documents. `cascade._last_html` is task-local (a ContextVar) because the scheduler shares
  one cascade instance across concurrent scrapes.
* **Trust gate** — every cascade layer's result goes through `scraper/trust.py::validate_scraped` (via `ScraperCascade._gate`). Never
  hardcode a price/title/rating/stock value, never accept a search-engine snippet as a price, never pick "the first search card"; a
  search card or reader result must match the product (id or URL slug). "Unknown" beats a guess. Tests: `tests/test_trust_gate.py`.
* **Offer details** — shipping, seller, condition, coupons etc. live in `scraper/offer_details.py` and are `NULL` unless the page states them. Text inference reads
  ONLY specific buy-box containers (never a `<main>`/`<body>` fallback), rejects amounts whose symbol names another currency, and never turns a conditional promo
  into a value. `copy_to_listing` clears fields the page no longer states. Never fold a coupon into the listed price.
* **Process-wide scraper state** (dedupe cache, Retry-After, circuit breaker, pacing floors) is reset between tests by `tests/conftest.py`; the scheduler and the
  rescrape endpoint must set `cascade.FORCE_FRESH` so they never read the dedupe cache. The breaker counts only blocking failures (`BLOCKING_FAILURES`).
* **Shopify prices** — Shopify's embedded variant JSON is in *minor units* (`"price":2940` = 29.40); `MINOR_UNIT_SOURCES` in `price_sanitizer` must never be
  re-interpreted by the price-parser arbiter, and `_is_shopify_minor_unit_hit` (base_parser) is what recognises the shape. Quoted/decimal prices are normal amounts.
* **Stock text** — never match out-of-stock phrases against `soup.get_text()`: hidden "notify me" templates and other variants' swatches carry them on in-stock pages.
  Use `scraper/stock_signals.page_says_unavailable` (visible text AND no active add-to-cart). An explicit schema.org availability is authoritative. Tests: `tests/test_real_world_fixes.py`.
* **Is it a product page?** A price is only accepted from a page that proves it: DOM-sourced prices need `page_type.has_product_evidence`; explicit collection/ItemList(≥2)/article markup
  (`declares_non_product_page`), category URLs (`trust.is_listing_url`), asset URLs and error-page titles are rejected; the L3/L3B search layers run only for URLs that pass
  `is_genuine_product_pdp_url`. Never loosen these to recover a store without re-running `scripts/measure_store_coverage.py` and the 'working' count.
* **Currency** — never default silently to USD: `currency.infer_currency_from_domain_or_text` knows country domains/subdomains, and `platform_currency` relabels markup whose
  currency contradicts the platform's own analytics amount. A page's explicit `priceCurrency` still wins unless the platform amount proves it wrong.
  **Never convert at an invented rate:** `convert_currency` returns `None` when either currency has no rate (it used to fall back to 1.0, so RUB 5,000 became "5,000" of anything). A caller either
  skips that amount (ranking, sums, medians, alert targets) or shows the native price in its own currency (`convert_or_native`, `display_currency_for`); the frontend's `convertPrice` returns `null`
  and `convertOrNative` labels the amount with the currency it is really in. Tests: `tests/test_currency_unknown_rates.py`.
* **First-party store APIs** — `scraper/official_api_resolvers.py` (Target RedSky, Best Buy priceBlocks; layer L0A) and `scraper/platform_apis.py` (Shopify `/products/<handle>.js`, layer L2B,
  only after the HTML layers failed) call a store's OWN product endpoint with a normal request. Each checks identity (response id == URL id), reports stock only when the response states it
  (Target's endpoint carries none, so stock stays unknown), takes currency from the response, and returns None when refused. These two modules call the store's own endpoint and add nothing evasive; the browser/CAPTCHA tooling lives in the layers listed under **Browser layers** below, and a store that still blocks us is covered by the extension. Tests use RECORDED responses (`tests/fixtures/official_api/`).
* **No invented values** — `tests/test_no_fabricated_values.py` fails on `price/shipping = parsed if x else 4.99`, `rating=4.5` and placeholder titles ("Tracked Product", "Marketplace Merchant").
  Unknown stays `None`. Do not weaken the scan; allow-list only a blocklist or policy constant with a reason.
* **Extension ingest** — `POST /extension/ingest` goes through `ScraperCascade.extract_from_rendered_html` (same pipeline and trust gate as a server scrape) and
  `ProductIngestionService.persist_scraped` (same persistence: price-sanity hold, stock evidence, offer details, canonical URL). Never reintroduce a separate extraction path for it.
  `extension/manifest.json` is the only list of stores the extension runs on. `node --test extension/tests/content.test.js` runs its logic in a simulated page.
* **Images** — an `<img>` that resolves to the page itself, banners/headers/promo badges/`broken_link` placeholders and UI glyphs are not product images (`image_resolver.REJECT_PATTERNS`,
  `normalize_product_image_url`); candidates are ranked by the product's own id/slug (`rank_image_candidates`). The missing-image fallback uses the TLS-impersonating fetch; the extension path
  cleans images locally (`_finalize_images_locally`). Check with `run_probe.py` (`priced_with_image`). Amazon galleries come from the page's own `colorImages.initial` block
  (`extract_amazon_gallery`, selected variant only; both the plain-array and `A.$.parseJSON('…')` forms); a search-card answer fetches the product page once for it. Tests: `tests/test_amazon_gallery.py`.
* **Search-card resolvers** (most L0 resolvers search the store with a title built from the URL slug) run only when `is_genuine_product_pdp_url(url)`; Flipkart and Myntra have store-specific proof.
  `ID_VERIFIED` (harness class) = price from the page DOM, product proven by the URL's own id (Amazon ASIN); it counts as working.
* **Gemini is on-demand, cheap and capped** — it stays enabled (`ENABLE_GEMINI`, default true, needs a key) but is only ever CALLED when the user presses "Ask Gemini" (`POST /intelligence/{id}/ai-dossier`) or runs a smart search: the product page itself never calls it. One cheap lite model (`GEMINI_MODEL`, a 404 model is remembered and refunded), one call per distinct question per `GEMINI_CACHE_HOURS`, `GEMINI_DAILY_CALL_LIMIT` per day (`services/gemini_budget.py`). Its answer must quote only figures from the data it was given and may not call a discount fake or say BUY NOW without 3+ readings over 7+ days (`ground_ai_result`); the built-in rules follow the same evidence rule. Tests: `tests/test_gemini_opt_in.py`.
* **Evidence rule for verdicts** — nothing may call a discount fake/inflated/genuine, an "all-time low", or "buy now" from fewer than 3 readings spread over 7+ days (`discount_authenticity`, `ai_studio.heuristic_deal`, `ground_ai_result`). Say "not enough history" and why. Cards must not claim a check that never ran (Ghost Pricing says "Not tested" unless a live comparison exists); modelled figures carry an estimate label.
* **Live progress and on-demand page reads** — `scraper/progress.py::report()` is called only where a step really starts (never for a step that does not run); `POST /products/scrape/stream` streams it. `GET /products/{id}/variants` (variants, volume tiers, minimum order, price-hidden-until-cart) and `POST /products/compare` read store pages on request; unknown stays None. Variant/RSC/tier extractors follow the same rules: no invented option names, stock only when stated, title-matched identity.
* **Discovery** (`services/cross_store_discovery.py`) reads each candidate's own product page before storing it (`_verify_candidates`); a different-product page is dropped, an unreadable one is stored as `SEARCH_CARD`. Bot-walled stores are never worked around: they come back as `check_in_your_browser` links. Never store a search-card price as if it were verified.
* **Frontend currency** — `CurrencyProvider` must not render children before the saved currency is read (children's effects run first and would fetch in USD). Settings must not override a locally chosen currency.
* **Acceptance gates for any change** — `pytest tests/`, `ruff check .`, `verify_rule1_deps.py`, `python scripts/run_probe.py` (live; FAIL must be 0) and, for coverage claims,
  `python scripts/measure_store_coverage.py --targets ../docs/TARGET_STORES.json` at concurrency <= 8.
* **Entity matching** — "same product?" rules live in `scraper/entity_matcher.py` (category rules) and `scraper/entity_invariants.py` (general
  different-product evidence). Any change must keep `tests/test_entity_invariants.py` green: it scores three labelled corpora
  (`tests/fixtures/entity_pairs*.py`) for zero false positives. Add a labelled pair for every new mismatch you find; do not just move the 0.35 threshold.
* **Consensus** — `html_product_engine` decides title and list price by agreement (`vote_title`, `vote_original_price`); never take the largest
  list price, never fill a missing price from another extractor, and a price tie keeps the winner.
* **Stock** — `ScrapedData.in_stock` defaults to True but that is NOT evidence: check `in_stock_known` / `stock_status` before treating it as
  fact. Persisting code must keep the last known value when the scrape was silent, and restock alerts need a *known* in-stock reading.
* **Cadence** — re-scrape timing is `services/scrape_cadence.py` (pure, unit-tested) via `scheduler._required_interval_for`; the 15-minute A failed scrape records WHY (`cascade.LAST_FAILURE_REASON` → `ScrapeAttempt.error_category`): transient failures retry from 1 h, walls (CAPTCHA/WAF/login) wait ≥ 12 h and are handed to the extension via `GET /extension/due`.
  `dispatch_due_listings` job is what makes sub-6-hour intervals possible. Do not re-introduce a tier-only interval.
* **Selector hints** — `cascade.SELECTOR_HINT` (a ContextVar) carries `StoreProduct.winning_selector` into the cascade; only `css:` / `amazon_dom:`
  selectors are replayable (`scraper/selector_memory.py`). The LLM price verifier (`price_verifier.py`) may only confirm/reject, never supply a price.
* **Related-product prices** — never read a price with `soup.select_one(...)` and call it the product's: the first hit can sit in a
  carousel/recommendation block. Use `UniversalPriceSanitizer.is_disqualified_node` / `strip_related_containers`
  (`RELATED_CONTAINER_KEYWORDS` is the single list). Tests: `tests/test_related_product_leaks.py`.
* **Layer vs failure** — `StoreProduct.scrape_layer_used` names the layer behind the price the listing HOLDS. A failed attempt must never overwrite it (no `"FAILED"`): record `scrape_error` instead; the UI shows "LAST KNOWN PRICE" when `scrape_error` is set. The per-store budget in the rescrape endpoint is `RESCRAPE_TIMEOUT_SECONDS` (90 s; an Amazon scrape can take 12-22 s under load).
* **Prices come from the buy box, never the page or the card text** — an Amazon page without a buy box (unavailable, cannot ship here) has NO price: sponsored ads, "value pick" widgets and "buying choices from X" text carry other products'/sellers' amounts. Use the Amazon parser (buy-box selectors after stripping carousels/ads); never a page-wide `span.a-price` or a regex over card text. The currency is the price text's own (`services/currency.explicit_currency`), not the domain's default. Check prices against a real browser with `scripts/verify_prices_in_browser.py`; "0 wrong" from the harness only means no price contradicted a source the harness had (the browser check of the major 50 found 2 wrong of 38, fixed: `docs/MAJOR_50.md`).
* **GTIN matches need a real GTIN** — `services/matching.py` merges products on an exact barcode at confidence 1.0, so the value must pass `services/gtin.valid_gtin` (legal length, GS1 check digit, not one repeated digit); UPC-A/EAN-13/GTIN-14 spellings of one barcode are the same (`gtin_variants`). A store id or placeholder in a gtin field is neither matched on nor stored.
* **Price witness** — `scraper/provenance.py` records where the fetched HTML spells out an accepted price (document SHA-256, verbatim matched text, character offset), stored as JSON in `store_products.price_witness` (migration `0003_price_witness`) and returned by the product API. Evidence only, never a gate: a price from a store API has no spot in the HTML and gets `None`.
* **No modelled features** — geo-arbitrage, resale/TCO curves, price-match policies, ghost pricing, spec scoring and review-drift were removed because they showed figures no scraper saw. Do not bring them back without a real data source. A price-chart marker means a real reading.
* **New arrivals and the monitor feed** — `services/new_arrivals.py` (+ `GET /discover/new-arrivals`): stores' own public catalogs only, price/currency/stock from `PlatformApis.try_resolve`, untracked products only. `services/telemetry_stream.py` can stream one JSON line per finished scrape to the local Terminal Scraper Warfare Monitor over TCP (`WARFARE_MONITOR_PORT`, default 0 = off, loopback only). `docs/MAJOR_50.json` is the must-cover list (`tests/test_extension_manifest.py` checks the extension covers all 50).
* **Naive datetimes** — SQLite returns naive datetimes for `DateTime(timezone=True)`; wrap with `scheduler._as_utc` before subtracting
  from `datetime.now(timezone.utc)` (a `TypeError` here is swallowed by the scheduler's broad `except` and silently stops re-scrapes).
* **Never swallow `NameError`** — the cascade wraps layers in broad `except Exception`; a missing import silently
  disables a layer (this happened to Playwright). `ruff check .` (F821) is the guard.
* **Second TLS stack** — L2C (`cascade._layer_2_rnet`) retries a blocked/empty L2 fetch with rnet (BoringSSL, its own Chrome profile and matching headers); redirects by hand through the SSRF guard. Do not add a header library that picks a random browser version: it contradicts the TLS target (that is why browserforge was removed).
* **Browser layers** — L4A Camoufox, L4B Chromium (patchright when installed, else Playwright) and L4C zendriver run only when `ENABLE_BROWSER_FALLBACK` (default true) AND the browser exists:
  `scraper/browser_setup.py` checks the exact build, falls back to any installed Chromium, and logs ONE warning with the fix (`python scripts/install_browsers.py`, which the installers and the
  Dockerfile run). Layer failures go through `cascade._log_layer_error` (first occurrence of each error type is a WARNING). Never log a layer failure at DEBUG only, and never catch a
  broad `Exception` without logging: that is how a version-mismatched browser used to return nothing for weeks. Tests: `tests/test_browser_layers.py`, `tests/test_cascade_end_to_end.py`
  (a real local server, a real browser, no mocks in the fetch path).
* **Browser identity** — the TLS target, User-Agent and `sec-ch-ua` of one request must describe the same Chrome. Take them from `scraper/browser_identity.py` (`CHROME_TARGET`,
  `CHROME_WIN_UA`, `CHROME_SEC_CH_UA`, ...). Never hardcode `"chrome124"` or `Chrome/128.0.0.0` (`tests/test_browser_identity.py` fails on it).
* **Migrations** — schema changes are Alembic revisions in `backend/migrations/versions` (idempotent, dialect-agnostic: no `PRAGMA`), applied by `init_database()` at startup, which fails loudly.
  Never add `ALTER TABLE` to `main.py`. A new column needs the model change AND a revision (`tests/test_migrations.py` checks they agree).
* **Exports and downloads** — every CSV cell built from scraped text goes through `exporter.safe_cell` (spreadsheet formula injection). A browser `<a href>` cannot send the login token, so the frontend downloads authenticated files with `downloadWithAuth()` (`lib/api.ts`), never a plain link. Unknown prices export as blank, never 0. Tests: `tests/test_exports.py`.
* **Background jobs** — start fire-and-forget work with `integrations._spawn_background` (asyncio only holds a weak reference to a task, and a dropped one can be garbage-collected mid-run); starting a whole-catalog scrape is admin-only. Windows `.bat` files must be CRLF and ASCII, with no `&` or `)` in echo text inside blocks (`.gitattributes` enforces the line endings).
* **Dependencies** — `pip-audit` gates CI. `curl-cffi` must stay >= 0.15 (older versions are vulnerable and only impersonate 2024 browsers). JWTs use PyJWT, not python-jose.
* **Frontend** — `next build` ignores TypeScript errors (`next.config.mjs`); run `npx tsc --noEmit` yourself. `npm run lint` must have 0 errors (CI gate); read the clock and `Math.random()` only in effects, handlers or lazy `useState(() => ...)`, never during render. See `eslint.config.mjs` for the two rules deliberately relaxed and why.
* **cascade.py layout** — constant tables live in `scraper/cascade_data.py` and pure helpers in `scraper/cascade_helpers.py`; `cascade.py` re-exports them, so `from app.scraper.cascade import is_challenge_page` still works. Methods that tests patch through module globals (`scrape`, `_execute_cascade_inner`) stay in `cascade.py`.
* **Extension** — never interpolate backend data into `innerHTML` without `escapeHtml`; backend calls from
  retailer pages go through the service worker relay.

## Scraper state and working rules (written 2026-10-14; read this before touching the scraper)

### Owner's hard rules (they have repeated them)
* **Headless browsers ONLY.** Never switch on `BROWSER_HEADED` / windowed Chrome, not even off-screen (it costs compute; a windowed phase was run by mistake once and its rows are kept apart in `backend/overnight_phase3_windowed_NOT_COUNTED.jsonl`).
* **No live trial-and-error against stores.** Repeated probing already got the owner's address blocked by some stores. Reason from recorded data (saved pages in `*.jsonl.html/`, `backend/tests/fixtures/html/agent_sonnet/*.gz`), test offline, then do ONE careful run. Advisor agents may probe live only when the owner says so, on disjoint store lists, with request logs.
* Free tools only; no accounts can be created by the assistant; paid proxies are out. Gemini is on-demand/capped (see rules above), the Gemini reader is OFF by default.
* Quality over speed (long timeouts), but never claim a coverage number the audit does not support. Report the strict number and the over-"stores that sell online" number, both.
* Push to GitHub only when the owner says so (commits are local: `git log --oneline | head`).

### Latest run (2026-10-16/17, all 850 stores, headless) and the registry swap
* Fresh full run: **673 / 850 clean = 79.2%** (own-market 658 = 77.4%; 82.5% of the 816 online stores; the offline audit covered 640 of the 673 priced stores and flagged only the 62 single-source ones). Phase 3 (71 stores labelled walled): 13 returned a price, 58 stayed blocked.
* **Registry swap (owner's decision, 2026-10-17):** the 34 stores the advisors found closed / no online shop / redirected to another country (`docs/coverage/swap_applied_2026-10-17.json`, backup of the old registry `store_registry_before_swap_2026-10-17.py.txt`) were replaced one-for-one by 34 live stores measured in one pass (`swap_candidates_batch1.json`, `backend/coverage_swap_batch1.jsonl`; 25 matched the store's own feed, 9 structured/corroborated). **Quote both numbers**: on the new list 673 + 34 = **707 / 850 = 83.2%**; on the ORIGINAL 816 online stores it stays 673 = 82.5%. Real but hard-to-read stores were NOT swapped out (that would measure the list, not the scraper).
* **Corrections after the run (2026-10-17):** two of the 673 were not real: costco.ca was priced from a customer-service help page and fluance.com from its extended-warranty pages (both now filtered). Batch 2 (`backend/coverage_batch2.jsonl`, 18 stores whose pages were junk: new page-selection rules in `scripts/measure_store_coverage.py`, 18 tests) re-measured costco.ca on real product pages and fanatical.com (both working now). casioindiashop.com answers every page with a 301 to support.casio.in (shop retired) and was swapped for reiss.com. **Current honest count: 673 clean + 35 swapped-in live stores = 708 / 850 = 83.3%; on the original online stores 673 / 815 = 82.6%.**
* **Sequential full run, started by the owner 2026-10-17 15:42, finished 2026-10-18 08:33 (concurrency 1, default settings): 716 / 850 clean = 84.2%** (own-market 704 = 82.8%; 66 DOM_ONLY single-source; 35/35 swapped-in stores work; on the 815 original online stores 681 = 83.6%). The run summary's "87.7% over 816 online" line is WRONG after the swap (it still subtracts the 34 swapped-out stores): use 850. 134 failed: 53 walled, 55 real page read but no price, 20 no product page found, 3 unreachable, 3 other: full list with causes in `docs/coverage/failed_stores_2026-10-18.md`. mindfactory.de now works (stock Edge tool). Raw results: `backend/overnight_phase*.jsonl`, `docs/coverage/targets_overnight.jsonl`.
* The run used the default layers, including the solver / anti-detect ones (see the audit in the memory notes); the assistant did not run it.
* Why more is not coming from page selection: of the 143 stores still failing, 55 are bot-walled, 25 are JS shells with no price in the HTML, ~17 are pinned to category/junk pages whose real product pages cannot be discovered (their "sitemap" and robots.txt are the HTML app shell, not XML), the rest are geo-gated (bestbuy.com shows a country picker from India), login-walled (dmm.com) or retired. Batch 2 gained 2 of 18 stores.
* Extractor fix: a `data-cy`/`data-testid` add-to-cart control (even disabled) counts as purchase evidence (`page_type._CART_MECHANISM_RE`; Oura). Offline analysis of the 56 "real page, no price": `docs/coverage/PATH_TO_95.md`.
* An internet outage during a run records false failures: if the owner reports one, move the rows written during it out of `overnight_phase*.jsonl` and re-run (as done 2026-10-16: 46 rows).
* PowerShell gotcha: variables are case-insensitive (`$w` overwrote `$W` and produced wrong working counts); use `backend/_progress.ps1` for run progress.

### Previous numbers (full careful run 2026-10-14, all 850 stores, headless)
* **671 / 850 clean = 78.9%** (own-market pages only: 654 = 76.9%; 17 stores were read only on another market's page of the same store). **82.1% of the 817 stores that actually sell online** (33 are closed / merged / redirected to another country's shop / no online shop: `docs/coverage/store_status_from_advisors.json`).
* 58 of the 671 are DOM_ONLY (a price read from visible markup only). Results: `docs/coverage/overnight_summary.md`, `targets_overnight.jsonl`, `audit_overnight.json`. The owner's target was 85-90%: NOT reached.
* What is left (run `backend/scripts/analyze_overnight.py`): **66 walled** (Cloudflare managed challenge 43, Akamai ~11, DataDome ~10, PerimeterX/Imperva/other), **57 "real page read, no price"**, **17 "no product page found"**, 3 unreachable.
* Advisors (Opus xhigh/high, Haiku max, Sonnet high) agree: from one residential Indian address the server-side ceiling is ~83-88%; the walled stores need the owner's own Chrome (`docs/coverage/walled_store_queue.html`, open in a normal browser with the extension) or a non-Indian exit address. Comparison and route taken: `docs/ADVISOR_COMPARISON.md`.

### Next steps the owner asked for (in this order)
1. The **57 "real page, no price"** stores. Triage showed most are junk/category/help pages pinned earlier, interstitials the old detector missed (fixed: `cascade_helpers._HUMAN_CHECK_TITLE`), region shops without prices, or JS pages whose price comes from a signed API. Work offline first: saved pages are in `backend/overnight_phase2.jsonl.html/<domain>/`, `overnight_phase3.jsonl.html/` and `overnight_redo.jsonl.html/`; `scripts/analyze_overnight.py` lists them. Real PDPs with Product JSON-LD but no price: dell.com/en-in, mediaexpert.pl, rode.com (variants without offers), brooksbrothers (IN), purplle, hifiman (brand page; the shop is store.hifiman.com), canadiantire.ca / sportchek.ca (price from an apim API with a page key, needs a browser capture).
2. The **17 "no product page found"** stores (a discovery problem: archive candidates `docs/coverage/archive_candidates.json`, advisor pins `agent_haiku_pins.json` / `agent_sonnet_pins.json`, `choose_candidates` address-shape picking).
3. Then the walled stores via the owner's browser pass or a different address.

### Cascade (layers in order; `backend/app/scraper/cascade.py`)
L0A first-party store APIs (Target, Best Buy US/CA, Nike, Uniqlo/GU, ASOS, **BWS, Takealot**) -> **L2F API Miner replay** (`api_miner.py`: a price call a browser tier learned for THIS product page; GET only, never GraphQL, never a price at a list index; 2 failed replays delete the recipe) -> L0 enterprise resolvers -> L1 httpx -> L2 curl_cffi -> L2C rnet / L2D primp / L2E impit (only after a wall) -> L2B platform JSON (Shopify, WooCommerce, Magento GraphQL) -> L3 search-card/reader/sidecar (mostly off) -> **L4 browser tier** `_race` (one browser at a time by default, `BROWSER_TOOL_PARALLEL=1`, staggered launches, budget 240 s, per-tool 120 s, stops after 2 real pages without a price, 20-minute per-domain cool-down after a fully challenged tier; order from `browser_tools.DEFAULT_ORDER`: selenium_driverless (most wins: 67 priced pages), Camoufox (15), SeleniumBase, VoidCrawl, Scout, Botasaurus, Crawlee, Patchright, Crawl4AI, Scrapling, Moli, zendriver, ..., Playwright) -> L6 managed API (key) -> optional Gemini reader.
* **Wall memory** (`session_manager.mark_walled/recently_walled/clear_walled`, `WALL_MEMORY_HOURS=6`): a store that walled a plain HTTP client skips L1/L2/L2C/L2D/L2E and goes straight to the browser tier (only if a browser participant is usable).
* A browser that rendered a real non-challenge page with no readable price is reported as a plain gap (`FAILED`), not as a wall; HTTP-only tools returning a 4xx body are not rendered pages (`ToolResult.status`).
* Tools live in the app venv (selenium-driverless, botasaurus, patchright, rebrowser, DrissionPage, pydoll, nodriver, camoufox, zendriver) or in isolated venvs run through `sidecar.py`: `~/phtools` (Scrapling, Crawl4AI, Crawlee, VoidCrawl, Brimp, wreq, Waymore, Spidermon, Hishel ...), `~/phtools_sb` (SeleniumBase UC/CDP), `~/phtools_cd` (changedetection.io), `~/phtools_node` (npm curlconverter), binaries in `~/phtools_bin` (moli, katana, gospider). Full matrix with evidence: `docs/TOOLS.md`. Env names: `PRICEHOUND_TOOLS_PYTHON`, `PRICEHOUND_TOOLS_BIN`.
* Own tools: Scout (`scout_engine.py`, raw CDP driver, fresh profile per run), the tool registry, the Wall Fingerprinter (`wall_vendor.py`), the Sidecar runner, the Gemini reader, the API Miner, archive discovery (`archive_discovery.py` via Waymore: product addresses WITHOUT contacting the store), `sitemap_discovery.py` (usp), binary tools.

### Rules learned from real pages (all have regression tests)
* **Listing families** (`trust.is_listing_url`): Fanatics-family team/category addresses (`...+z-<n>` without `+p-`/`o-<id>`), LEGO `/themes/<x>`, Abercrombie/Hollister `/shop/wd/<department>` (but `/shop/wd/p/<product>` IS a product), HSN picks, Estee Lauder product-catalog, `...-collection` under a section. A product marker segment (`/p/`, `/product/`, `/products/`) always wins over these.
* JSON-LD: an AggregateOffer's sub-offers inherit the parent currency; structured price strings are plain decimals ("997.450" = 997.45) except dot-thousand currencies (IDR, VND, CLP, KRW, JPY ...); `json-repair` and `chompjs` are the fallbacks for broken blocks; `frostwork` reads JSON-LD blocks ~50x faster than bs4.
* Crossed-out prices: whole class tokens only (`old-price`, `compare-at`, Magento `data-price-type=oldPrice`); "A Member rate of $X will be applied" and `as low as` / `starting at` are never the price; taobao/tmall/jd are CNY.
* Interstitials that announce themselves in the title (Human Verification, Are you a robot/human?, Help us verify real visitors, Pardon Our Interruption ...) are challenge pages.
* Locale: a US/IN registry store is measured on its own market's pages (`measure_store_coverage.locale_reason`); GLOBAL stores prefer own/English markets; pages of another market are credited separately (`discovery="other_market_pin"`, `docs/coverage/pinned_pages_other_market.json`). Never pin protection plans, gift cards, tracking redirects (`_NOT_A_GOOD_RE`), listing families, or pages with `%23` / `/akam/`.
* Currency labels: `format_currency_amount` uses ISO minor units (py-moneyed): KWD 3 decimals, JPY/KRW/IDR/VND/CLP none.

### Coverage harness and the careful run (`backend/scripts/`)
* `measure_store_coverage.py` (per store: discover pages -> scrape -> classify; resumable via `--out`; options `--pins`, `--domains`, `--max-products`, `--max-attempts`). Pins are written only from pages that returned a price. Discovery order: store API, Shopify feed, sitemap (candidates chosen by address shape: the store's biggest shapes, own market, no junk/listing), home links, search, then the public archives. Stores on the validated WALL list are not probed for sitemaps (archive only). Per-page timeout 480 s; a store timeout keeps the pages already measured. Two walled pages in a row stop a store.
* `run_overnight.py` = 3 phases (1: worked before, concurrency 5, 1 page; 2: other non-walled, concurrency 3, 3 pages; 3: walled, concurrency 2, 2 pages; all headless), chunks of 40 in fresh processes with a watchdog for a finished-but-hung chunk, ban detection on phase 1, final audit + `overnight_summary.md`. The second pass of failed stores is `measure_store_coverage.py --out overnight_redo.jsonl --domains $(cat redo_domains.txt)`; the summary merges it.
* Other tools: `validate_urls.py` (every registry/pinned address -> OK/WALL/DEAD/BAD_HOST), `audit_measured_pages.py` (offline false-positive audit), `analyze_overnight.py` (what is left, by cause), `archive_pins.py` (archive candidates), `make_walled_queue.py` (links for the owner's Chrome), `verify_tools.py` / `bench_fetchers.py` (tool checks and benchmarks).
* **Windows/launcher gotchas:** background processes die when the Claude session resets (a run once sat dead for 8 h): launch long jobs as Windows scheduled tasks (`schtasks /Create ... /TR C:\Users\siddh\ph_overnight.bat 2`, then `/Run`; tasks PriceHoundOvernight1, PriceHoundOvernight23, PriceHoundPhase2/3). A `.bat` splits `1,2,3` at commas (use `%*`) and two instances cannot share one stdout log. Python written in a Bash heredoc has its double backslashes collapsed (a `"\\b"` becomes a real backspace): write patch scripts with the Write tool or build backslashes with `chr(92)`. Do not run `pytest` and a coverage run together on this small-memory machine (free memory fell to ~600 MB and the run crawled); stop the Next dev server while a long run needs the memory.
* `docs/coverage/` holds the evidence: `store_status_from_advisors.json`, `agent_*` (advisor notes/pins), `archive_candidates.json`, `pinned_pages*.json`, `walled_store_queue.html`, `tool_bench.json`.

### Running the app for the owner
* Backend `http://127.0.0.1:8010` (task `PriceHoundAppBackend`, data in `backend/data_app`, `GEMINI_API_KEY` blank), frontend **`http://localhost:3010`** (task `PriceHoundAppFrontend`, `NEXT_PUBLIC_API_URL=http://127.0.0.1:8010/api/v1`). Use `localhost`, not `127.0.0.1`.
* Frontend (Receipt / Trailhead / Lanes themes, product + alerts pages, honest evidence states): see `frontend/CLAUDE.md`. Open items: the Stores/Audit pages are scraper-health dashboards (they contradict "price tracking only"), and several unused demo components still carry made-up data.

## Standing rules

See [`AGENTS.md`](AGENTS.md) (dependency completeness, secrets, honest coverage claims, no self-certification,
test isolation, security invariants).
