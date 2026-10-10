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

## Standing rules

See [`AGENTS.md`](AGENTS.md) (dependency completeness, secrets, honest coverage claims, no self-certification,
test isolation, security invariants).
