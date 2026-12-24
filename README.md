# 🐕 PriceHound

Self-hosted, multi-store price tracker: scrape product pages through a layered anti-bot cascade, keep an honest
price history, and get alerts, deal ratings and price-integrity checks (fake "was" prices, bad parses, price
discrimination) — with a Next.js dashboard, a FastAPI backend and a Chrome/Edge companion extension.

## This workspace copy

- **Claude** supplies the application base, including shared alert evaluation, held-reading confirmation, and a dashboard that keeps the true age of cached prices.
- **Codex** contributes the pinned dependency set and the extension's alternate local backend port. The Windows launcher uses port 8010 by default. For an existing local backend on 8090, set the address in the extension popup.
- **Antigravity scraper** contributes locale-aware parsing of prices in embedded storefront data.
- **Antigravity Clean Edition** contributes support for nested pricing and inventory in that same data. The decoder still checks that a candidate matches the page's product before using its price.

This copy starts with a fresh PriceHound database. Historical coverage reports describe the runs recorded in those reports. See [FINDINGS.md](FINDINGS.md) for the earlier consolidation work.

## Quick start

**Windows** — first time: double-click `INSTALL_AND_RUN.bat` (installs everything, then starts the app). Every time after: double-click `PriceHound.bat`
(starts the backend on 8010 and the dashboard on http://localhost:3010 without console windows, builds the dashboard when its code changed, opens the browser;
a copy that is already running is simply opened). `PriceHound.bat stop | restart | status | shortcut` (the last one puts a PriceHound icon on the Desktop). Logs: `backend\logs\`. **macOS / Linux** — `./INSTALL_AND_RUN.sh`.
Both create the virtualenv, install backend + frontend dependencies and start the two servers.

Manual:

```bash
# backend  (http://127.0.0.1:8010, docs at /docs)
cd backend
python -m venv .venv && .venv/Scripts/activate        # source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
python run.py

# frontend (http://localhost:3010 with the launcher; `npm run dev` serves 3000)
cd frontend
npm ci --legacy-peer-deps
npm run dev
```

Browser extension: `chrome://extensions` → Developer mode → *Load unpacked* → select `extension/`
(details in [`extension/README.md`](extension/README.md)).

## Running modes and the security model

| | `PRICEHOUND_ENV=development` (default) | `PRICEHOUND_ENV=production` |
|---|---|---|
| Anonymous requests | run as a local **guest** (admin-capable, random never-disclosed password) so a single-user install works without signing in | **401** — every request needs a login (JWT) or personal API key |
| `SECRET_KEY` | optional: a random key is generated once and stored in the data dir | required, ≥ 32 chars, placeholders rejected at startup |
| `/health` | full diagnostics | liveness only |
| Telegram webhook | open (for local testing) | disabled until `TELEGRAM_WEBHOOK_SECRET` is set |
| Sign-up | open | open — register **your own account first**, then set `ALLOW_REGISTRATION=false` (the first account becomes admin) |

* The **first account you register becomes the administrator**; later accounts are regular users. Admin-only: scraper
  gateway & proxy pool, audit/health telemetry, deleting catalog products.
* Personal API keys are stored as SHA-256 digests; the raw key is shown once.
* Every server-side fetch of a user-supplied URL goes through an SSRF guard (public hosts only, re-checked on each
  redirect). The image proxy additionally verifies TLS and caps download size.
* All mutable runtime state (image cache, session vault, learned strategies, integration settings) lives in
  `PRICEHOUND_DATA_DIR` (default `backend/data/`, git-ignored) — never in the source tree.
* Copy `.env.example` → `backend/.env` and see the comments there for every setting.

## Tests, lint, type-check

```bash
cd backend
pytest tests/                       # about 2,300 tests (2026-11-01, run in two halves), all passing; about 11 minutes
ruff check .                        # defect rules only (see ruff.toml)
python verify_rule1_deps.py         # every import in app/ is declared in requirements.txt

cd ../frontend
npx tsc --noEmit                    # next.config.mjs ignores type errors during `next build`, so run this explicitly
npm run build
```

The test-suite redirects the database, data dir and secrets to a throw-away temp directory and clears third-party
credentials (`conftest.py`), so it never touches your real data or calls paid APIs.

## Layout

```
backend/    FastAPI + async SQLAlchemy (SQLite WAL; Postgres via DATABASE_URL), scraper cascade, scheduler, alerts
frontend/   Next.js 16 (App Router, React 19) + Tailwind + Chart.js
extension/  Manifest V3 companion (popup ingest + inline overlay; backend calls relayed through the service worker)
desktop/    PyWebView/Tk shell
infra/      docker-compose (Postgres + Redis + backend + frontend)
docs/       history notes
```

## Scraper cascade (what actually runs, in order)

`L0` public retailer APIs → `L1` httpx (skipped for hard targets) → `L2` curl_cffi TLS impersonation / `L2C` rnet (a second, independent TLS stack) →
`L3` Amazon search-card resolver / `L3B` store-search resolver → `L3C` edge reader (**third-party**, `r.jina.ai`, opt-in) →
`L3D` local sidecar → `L4A` Camoufox / `L4B` Chromium (patchright or Playwright) / `L4C` zendriver (on by default, `ENABLE_BROWSER_FALLBACK=false` turns them off; each is skipped with one warning if its browser is not installed — run `python backend/scripts/install_browsers.py`; the browser layers return the product page, never a search page) →
`L6` managed API (if a key is configured). (The old `L5` search-engine-snippet layer was deleted: snippet prices are never accepted.)

### Anti-Bot Evasion & Automated CAPTCHA Solving (Active & Allowed)

Automated CAPTCHA solving and anti-bot evasion are enabled by the owner's decision (no legal review of it exists; see the quality roadmap, section 8, item 4) across PriceHound (`ENABLE_CAPTCHA_SOLVING=true`):
* **Zero-API Local Solvers**: Prioritizes 100% local, free algorithmic solvers without third-party API keys:
  * **Audio Transcription**: Automated reCAPTCHA v2 and hCaptcha accessibility challenge solving via local speech recognition.
  * **Computer Vision & OCR**: OpenCV morphological denoising + bilateral filtering + neural model OCR for Amazon WAF / robot checks and alphanumeric image captchas.
  * **Slider Puzzle Solvers**: OpenCV Canny notch profiling and template matching for drag-and-drop puzzles.
  * **Humanized Kinematics**: Minimum-jerk trajectory physics ($10t^3 - 15t^4 + 6t^5$) with physiological micro-tremor, overshoot, and corrective retraction to satisfy behavioral velocity checks.
* **Evasion & Stealth Browsers**: Integrated Camoufox (anti-detect Firefox), Patchright (un-instrumented Chromium), Botright, and SeleniumBase UC with JA3/JA4 TLS fingerprint impersonation.
* **Cascading Token Failover**: Optional automated fallback across external solvers (NopeCHA, CapSolver, 2Captcha, AntiCaptcha) if local methods require escalation.

### What counts as a trustworthy price

Every layer's result passes `backend/app/scraper/trust.py` before it is accepted. A price must come from the product page itself
(structured data, the store's parser/DOM) or the store's own API, and be internally consistent: not a page/brand title, not a
homepage URL, not a placeholder (≤ 2) without structured data, not above a per-currency ceiling, list price dropped when it makes no sense,
and — for search cards and third-party readers — matching the product (id or URL slug incl. storage size). Results carry `price_source`
and `identity_verified`. Independent on-page signals (OpenGraph/microdata) are compared with the chosen price (`price_corroboration`: agree / single / conflict), and a *changed* price that conflicts is held for a second reading. Transient fetch errors (timeouts, 5xx) are retried with jittered backoff; a 429 is never retried and its `Retry-After` is honoured; a redirect to a homepage is a failure.
Besides the price a listing records what the page states about **condition, seller (first-party vs marketplace), shipping cost / free-shipping threshold, coupons, price validity, unit and subscription price** (`NULL` = not stated). `landed_price` = price + shipping (only when shipping is known); `coupon_price` = the price *if* a coupon applies. Amounts in another currency than the page, conditional promotions and site-wide banners are never read as this item's.
Scrape politeness: transient errors are retried with backoff, `Retry-After` is honoured, one half-open probe at a time after a block, real response times feed the pacing, proxy failures are quarantined, identical scrapes within `CACHE_TTL_SECONDS` are deduplicated (the scheduler and the rescrape button always fetch live), and `ENFORCE_ROBOTS_TXT=true` honours robots.txt (off by default).
Stock is stored as `in_stock` / `out_of_stock` / **`unknown`** (`stock_status`): a page that does not say is stored as `unknown` and never triggers a restock alert. The API shows such a listing as "in stock" in one case only: its price was read from the store's own structured data in the last 72 hours (`services/stock_inference.py`: a priced page with no unavailability signal). Never for Amazon, search cards, readers or store APIs.
The selector that read a listing's price last time is replayed on the next scrape to detect layout drift (visible on the Audit page) and as a fallback; when it stops matching, a new one is learned from the page in the same scrape (hashed class names are never used).
"Is this search result the same product?" is decided by `entity_matcher` plus `entity_invariants` (another model/generation/size/audience/accessory/format is a different product); labelled corpora in `tests/fixtures/entity_pairs*.py` guard it.
Optional `ENABLE_LLM_PRICE_VERIFY=true` lets Gemini *confirm or reject* a doubtful price (it can never supply one; its answer must quote the page verbatim; a page excerpt is sent to Google).
Re-scrape frequency adapts per listing (store tier, price volatility, closeness to an alert target, consecutive failures); a 15-minute dispatcher finds what is due.
**If nothing passes, the scrape fails honestly and no row is written**; a blocked store stays blank rather than
showing a guess. Foreign-market prices in the Geo-Arbitrage tab are a labelled model, not scraped data.

Everything that forwards a product URL to a third party (layer L3C, the image-enrichment fallback and the Newegg page reader)
is **off by default** and enabled with `ALLOW_THIRD_PARTY_READERS=true`. Cross-store *discovery* (`/products/{id}/discover`)
still sends product-title search queries to public search engines and is not covered by that switch.
A genuine HTTP 429 stops escalation; challenge pages do *not* (escalating past them is the point of the cascade).

## Store coverage — honest numbers

**Status on 2026-11-01 (read this first; the figures after it are older).** The registry holds **2,000 stores** (India 750, US 500, world 750; `docs/STORE_LIST_2000.csv`). The 2,000-store crawl
has ended and its file `backend/coverage_2000.jsonl` holds **1,882 of the 2,000 stores** (118 are not in it). Of those 1,882, **1,210 (64.3%) gave a real price that is verified, corroborated or from the
store's own feed, and 1,432 (76.1%) if single-source readings are counted; 164 of those single-source stores were priced only through a third-party reader that is now off by default, so subtracting those 164 stores it is 1,268 (67.4%): a subtraction, not a re-measure with the reader off (other layers may have priced some of them)**; a further 34 pages were read properly and say "unavailable" (no price), which the older "working" figure also counts
(66.1% and 77.9%). Full table and method: `docs/coverage/POST_CRAWL_REPORT_2026-11-01.md`. Independent critics rated the whole product 4.0 to 5.3 out of 10 (latest 5.3, round 5); what they found, what was
fixed and exactly what is needed for 9.8 is in [`docs/QUALITY_ROADMAP_2026-10-31.md`](docs/QUALITY_ROADMAP_2026-10-31.md). Done since: a Host-header guard, CORS limited to the dashboard's own addresses, the
third-party reader off by default (`ALLOW_THIRD_PARTY_READERS=false`), personal-data export and erase, an accessibility and phone-width audit. Known open items: development mode still serves a guest
admin to loopback requests, browser profiles are unencrypted, no human has hand-checked prices yet, and CAPTCHA auto-click stays on (the owner's decision).


(Older count, 850 stores, from `app/scraper/all_850_stores.py`; the registry has since grown to 2,000.) Of those, 14 have dedicated HTML parser modules
(`app/scraper/parsers/`), 25 have dedicated store modules (`app/scraper/stores/`), and 47 carry selector overrides;
the rest rely on Schema.org JSON-LD / embedded-state / platform (Shopify, WooCommerce, Magento) extraction.
Registered ≠ working. Measured live on 2026-10-02 (default settings, one Indian IP, ≤ 2 product pages per store): **333 of 850 stores (39%) give a verified or corroborated price**, 61 more a plausible DOM-only price, 0 a price that disagrees with the store's own feed; 276 returned no price, 114 had no discoverable product page, 56 were blocked (HTTP 403/429), 10 unreachable. Bot-protected retailers (New Balance, REI, JD Sports, StockX, ...) need an opt-in managed scraping API; the opt-in browser layer recovered 11 of 31 JavaScript-only stores. Re-measure any time with `python scripts/measure_store_coverage.py --out coverage.jsonl` (details and caveats: FINDINGS.md section 13).

**Target list** (`docs/TARGET_STORES.json`: 200 Indian, 100 US, 200 worldwide stores, measured with `--targets`): **211 of 500 (42%)** give a verified or corroborated price (India 128/200, US 26/100, world 57/200), 0 a wrong price; the baseline before the
first-party API resolvers and the discovery fixes was 193 (38%) on the same definition (Amazon counted as `ID_VERIFIED`: price from the page, product proven by the ASIN in the URL). US and world retailers are mostly bot-protected: for those the browser extension (reads the page your own browser rendered, through the same trust gate) is the route, and
the opt-in browser layer recovered 8 of 19 JavaScript-only target stores. Details and caveats: FINDINGS.md section 15.
