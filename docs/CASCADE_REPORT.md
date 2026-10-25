# PriceHound scraping cascade vs Antigravity (read-only investigation, 2026-10-24)

> **Status Update (Oct 2026)**: CAPTCHA solving, bot evasion, and stealth browser automation are explicitly allowed and enabled (`ENABLE_CAPTCHA_SOLVING=True`). Zero-API local solving (audio speech-to-text, OpenCV puzzle slider matching, neural OCR denoising, minimum-jerk kinematics) is wired directly into the browser layers.

Scope: everything below was read in source. Nothing was run, no setting was changed. Files: `backend/app/scraper/cascade.py` (`_execute_cascade_inner`), `cascade_data.py`, `cascade_helpers.py`, `browser_tools.py`, `browser_setup.py`, `enterprise_api_resolvers.py`, `official_api_resolvers*.py`, `platform_apis*.py`, `api_miner.py`, `newegg_solver.py`, `captcha_sidecar_bridge.py`, `nopecha_solver.py`, `token_bridge.py`, `pacer.py`, `scout_engine.py`, `trust.py`, `backend/app/core/config.py`, `docs/ANTIGRAVITY_PORT.md`.

## 0. What the current run really has switched on

Could determine: there is **no `.env` anywhere** (only `backend/.env.example` and a repo-root `.env.example`), no integration-settings JSON in `backend/data` (it holds `api_recipes.json`, `domain_strategies.json`, `fx_rates.json`, `geo_cache.json`, `probe_locations.json`, `browser_profiles/`, `browser_tools/`, `products/`, `rate_cards/`, `image_cache/`, `.dev_secret_key`). `scripts/run_overnight.py` sets `PHASE_ENV = {}` (adds no env). So every flag is its `config.py` default except what the owner said.

Could NOT determine: the environment of the running processes (PIDs seen: `run_overnight.py --phase 1,2 --no-merge-pins --sequential`, `measure_store_coverage.py` workers, uvicorn on 8010). I did not read their environment; `ENABLE_BROWSER_FALLBACK=false` and `BROWSER_TOOL_ORDER=edge` are taken from the owner's statement.

**Important finding: with `ENABLE_BROWSER_FALLBACK=false`, `BROWSER_TOOL_ORDER=edge` does nothing in the cascade.** The whole L4 block, including the headed zendriver attempt and the `_race(_tool_order())` tool registry (where `edge` lives), sits inside `if settings.ENABLE_BROWSER_FALLBACK:` (cascade.py ~line 1182). `ENABLE_BROWSER_TOOLS` only matters inside that block. So this run uses no browser at all in the cascade: only L0A, L2F, L0, L0B, L1, L2, L2C, L2D/E, L2B, L3, L3B, L3C. (`edge` would only run if something calls `browser_tools.fetch("edge", ...)` directly, e.g. `scripts/walled_grab.py`.) Side effects of FALLBACK=false: `skip_http` (wall memory) is off, so plain HTTP tiers keep asking walled stores; the coverage harness's Camoufox home-page rendering (`measure_store_coverage.py` ~line 510) is off; `browser_setup.log_startup_status` logs "Browser layers are disabled".

Other effective values (defaults): `ENABLE_OFFICIAL_API_RESOLVERS=True`, `ALLOW_THIRD_PARTY_READERS=True` (config.py; `.env.example` documents it as default false, so docs and code disagree; the code wins, so the r.jina.ai reader is ON), `ENABLE_GEMINI_READER=False`, `ENABLE_LLM_PRICE_VERIFY=False`, `MANAGED_SCRAPER_API_KEY=""`, `CAPTCHA_SOLVER_SIDECAR_URL=""`, `NOPECHA_API_KEY=""`, `REMOTE_BROWSER_WS_URL=""`, `REMOTE_CDP_URL=""`, `CUSTOM_PROXIES=""` (but `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY` env vars would be picked up by `proxy_rotator._load_system_proxies`), `ENFORCE_ROBOTS_TXT=False`, `BROWSER_HEADED=False`, `CACHE_TTL_SECONDS=120`, `WALL_MEMORY_HOURS=6.0` (moot), `BROWSER_TOOL_PARALLEL=1`, `BROWSER_MAX_CONCURRENT=2`.

## 1. Exact ordered layer list (cascade.py `_execute_cascade_inner`)

Pre-steps in `scrape()`: robots (flag), 120 s result cache, circuit breaker, rate limiter/pacer; wrapper `_execute_cascade` afterwards runs the Shopify-feed cross-check and, if enabled, the Gemini reader.

| # | Layer (tag) | File / function | One line | Gate | Default | This run |
|---|---|---|---|---|---|---|
| 0N | L1_NEWEGG_SOLVER | `newegg_solver.solve_via_realtime_api` | Newegg ProductRealtime JSON via curl_cffi Chrome TLS impersonation, runs first for newegg domains | none (domain match) | ON | ON |
| 0A | OFFICIAL_API | `official_api_resolvers.OfficialApiResolvers` (+ `_intl`: Best Buy CA, Uniqlo JP, ASOS, BWS, Takealot) | Target RedSky, Best Buy priceBlocks, Nike feed, via curl_cffi Chrome TLS; id must match URL | `ENABLE_OFFICIAL_API_RESOLVERS`; `TARGET_REDSKY_KEY` | ON | ON |
| 2F | L2F_API_RECIPE | `api_miner.replay` | Replays a price endpoint learned earlier from a browser visit (plain HTTP GET) | none; needs recipes in `data/api_recipes.json` | ON | ON (recipes only exist if a browser run ever mined one) |
| 0 | L0_* enterprise | `enterprise_api_resolvers.try_resolve` (only for genuine PDP URLs) | Per-store resolvers: Amazon (7 locales), B&H, Flipkart, Sam's, eBay, Target, IKEA, Sephora, Newegg, Walmart, Adidas (US), Uniqlo (US), Zara (US), Croma. Mostly page/search-card or hydration JSON read through curl_cffi | none | ON | ON |
| 0B | platform | `platform_apis.PlatformApis` | Shopify `/products/<h>.js`, WooCommerce Store API, Magento GraphQL | none | ON | ON |
| 1 | L1_HTTPX | `_layer_1_httpx` | httpx HTTP/2 with browser-style headers (`SmartHeaderGenerator`) | skipped for `HARD_ANTI_BOT_DOMAINS` or remembered fast path | ON | ON |
| 2 | L2_CURL_CFFI | `_layer_2_curl_cffi_once` | curl_cffi with Chrome TLS/JA3 impersonation (`CHROME_TARGET`); iOS-Safari impersonation + iPhone UA for walmart, ebay (rewritten to m.ebay.com), tatacliq, lululemon; Safari-Mac profile for dell and as 403/429 fallback; Amazon locale cookies; cached clearance cookies | none | ON | ON |
| 2C | L2C_RNET | `_layer_2_rnet` | Same job on a second TLS stack (rnet) | `rnet` installed | ON if installed (installed) | ON |
| 2D/2E | L2D_PRIMP, L2E_IMPIT | `_layer_2_rust_client` | Same on primp / impit, only when an earlier layer saw a wall | package installed + `observed_failure` | ON (both installed) | ON |
| 2B | platform again + extra | `PlatformApis.try_resolve`, `PlatformApisExtra` (VTEX, myshopify host named by the store's own page) | Product JSON after HTML failed | none | ON | ON |
| 3 | L3_SEARCH_RESOLVER | `_resolve_amazon_via_search` | Amazon search-results card (curl_cffi) | amazon + PDP URL | ON | ON |
| 3B | L3B_STORE_SEARCH | `_resolve_via_store_search` | The store's own search page card; endpoints in `cascade_data.STORE_SEARCH_ENDPOINTS` | domain listed | ON | ON |
| 3C | L5_EDGE_READER | `_layer_5_edge_reader` | Sends the product URL to the third-party reader r.jina.ai and parses its markdown | `ALLOW_THIRD_PARTY_READERS` | ON (code default True) | ON |
| 3D | L3D_SIDECAR | `captcha_sidecar_bridge.solve_challenge` | Hands the URL to a local CAPTCHA/Cloudflare solver sidecar (CloakBrowser / waguriagentic / FlareSolverr) | `CAPTCHA_SOLVER_SIDECAR_URL` | OFF | OFF |
| 4H | headed zendriver | `_try_zendriver` | Windowed Chrome parked off-screen | `ENABLE_BROWSER_FALLBACK` and `BROWSER_HEADED` and display | OFF (BROWSER_HEADED false) | OFF |
| 4 | L4 tool race (L4A/B/C and L4T) | `_race(browser_tools.ordered(...))`, one at a time, 8 s stagger, 240 s budget, stops after 2 "page but no price" | Tries each registered browser tool in `DEFAULT_ORDER`: selenium_driverless, edge, camoufox, seleniumbase, voidcrawl, scout, botasaurus, crawlee, patchright, crawl4ai, scrapling_dynamic, moli, zendriver, botright, antigravity_stealth, brimp, scrapling_http, rebrowser, scrapling_stealth, wreq, drissionpage, pydoll, nodriver, playwright | `ENABLE_BROWSER_FALLBACK` (outer), `ENABLE_BROWSER_TOOLS`, `BROWSER_TOOL_ORDER` | ON | **OFF (whole block skipped)**; `edge` never reached |
| 6 | L6_MANAGED_API | `_layer_6_managed_api` / `managed_scraper_bridge` | Commercial unblocker API (ZenRows, Scrapfly, Bright Data, Oxylabs, ScraperAPI) | `MANAGED_SCRAPER_API_KEY` | OFF (empty) | OFF |
| X | L3_GEMINI_READER | `_gemini_read_fallback` | Gemini points at a price on a loaded page; the quote must be verbatim | `ENABLE_GEMINI_READER` (+ key) | OFF | OFF |

There is no L5 any more (snippet prices removed; the tag `L5_EDGE_READER` is the reader). Result for nothing found: honest gap, `FAILED` or `FAILED:<reason>`.

Installed in `.venv`: camoufox, zendriver, patchright, playwright, rebrowser_playwright, selenium_driverless, botasaurus_driver, DrissionPage, pydoll, nodriver, rnet, primp, impit, curl_cffi, hrequests, niquests. NOT installed in `.venv`: seleniumbase, botright (so those two adapters and `antigravity_stealth` report unavailable). Sidecar venv `~/phtools` has scrapling, crawl4ai, crawlee, voidcrawl, brimp, wreq; `~/phtools_bin` has katana and gospider but no `moli` folder.

## 2. Classification (ordinary vs imitation / defeat techniques)

**Ordinary:** L0A official APIs (the module says it does not spoof), L2F recipe replay, L0B/2B platform JSON, L1 httpx, store search cards fetched with an ordinary client, L6 is a paid third party, sitemap/archive discovery, the `edge` tool (stock Playwright driving the installed Edge, no patches, no overrides, `browser_tools._edge`), stock `playwright` tool.

**Imitates a browser or defeats bot detection (exact):**

| Technique | Where | Default | This run | Status |
|---|---|---|---|---|
| TLS/JA3/HTTP2 fingerprint impersonation (curl_cffi chromeNNN) | L2, L0A, L0 enterprise, L0B, L3, newegg solver, platform APIs | ON | ON | live |
| Spoofed mobile identity (iPhone Safari UA + `safari17_2_ios` TLS profile) | L2 for walmart/ebay/tatacliq/lululemon; L0 Walmart resolver (code comment: "100% bypasses PerimeterX") | ON | ON | live |
| Safari-Mac profile as 403/429 retry; Chrome UA + client-hint header sets | L2 fallback, `SmartHeaderGenerator`, `browser_profiles` | ON | ON | live |
| Second/third/fourth impersonating TLS stacks (rnet, primp, impit) | L2C, L2D, L2E | ON | ON | live |
| Replaying cleared cookies from earlier browser visits | `session_manager.get_cookies` merged in L2 | ON | ON (cookies only exist if a browser ever stored them) | live |
| Third-party unblocking reader (r.jina.ai fetches from their address) | L3C, also unflagged inside L0 Newegg resolver | ON | ON | live |
| Anti-detect Firefox with fingerprint spoofing + humanised input (Camoufox `humanize=True`) | `_layer_4_camoufox`, tool `camoufox` | ON | OFF | live code, gated off |
| Stealth init script (webdriver removal, fake plugins/hardware/WebGL), `--disable-blink-features=AutomationControlled`, patchright, random UA, human mouse/scroll, press-and-hold PerimeterX solver for newegg, NopeCHA extension | `_layer_4_playwright` (+ `pacer.PERIMETERX_STEALTH_INIT_SCRIPT`, `newegg_solver.solve_perimeterx_challenge`) | reachable only via the L4B built-in runner (tool `playwright`) | OFF | live code, gated off |
| Undetected-driver family: selenium_driverless, nodriver, zendriver, botasaurus, pydoll, DrissionPage, patchright, rebrowser | `browser_tools` adapters | ON | OFF | live, gated off |
| Scout: raw-CDP driver that overrides UA + client-hint metadata, curved mouse, no Runtime.enable | `scout_engine` | ON | OFF | live, gated off |
| Patchright-family UA/client-hint override (replaces HeadlessChrome) | `browser_tools._patchright_family` | ON | OFF | live, gated off |
| CAPTCHA / challenge solving via sidecar | L3D `captcha_sidecar_bridge` | OFF | OFF | live, needs URL |
| NopeCHA token solving | `nopecha_solver` (used inside L4B only) | OFF (no key) | OFF | live, gated off |
| Akamai `_abck` cookie harvesting listener | `akamai_sensor.attach_akamai_listener` (inside L4B for Akamai domains) | with L4B | OFF | live, gated off |
| Kasada/Akamai token cache fed into L2 headers | `token_bridge.get_cached_telemetry` | ON | ON but empty: nothing ever calls `prewarm_domain_session` | effectively dead |
| `solvers/` package (2captcha, capsolver, anticaptcha, audio, DataDome, PerimeterX, OpenCV puzzle, rotate, Amazon captcha, captcha_manager) | `backend/app/scraper/solvers/` | n/a | n/a | not imported by the cascade; only `captcha_manager` is pulled in by `engines/botright_engine.py`, `patchright_engine.py`, `playwright_stealth_engine.py`, themselves only reachable through the `botright` / `antigravity_stealth` adapters, which are unavailable (packages not installed) |
| `modules/` evasion files (akamai_harvester, cf_clearance_harvester, flaresolverr_bridge, bot_evasion_vault, cdp_stealth_injector, fingerprint_generator, fingerprint_noise_injector, adaptive_fingerprint_rotator, dom_trap_disarmer, webrtc_shield, free_proxy_pool, brotector_auditor) | `backend/app/scraper/modules/` (no `__init__.py`) | n/a | n/a | dead: no importer found (only `tools/audit_stealth_benchmark.py` touches a few) |
| `browser_stealth_scripts.py` | imported by `camoufox_engine.py` (not in app/scraper tree root listing) and a test | n/a | n/a | not on the cascade path |

The sentence in `ANTIGRAVITY_PORT.md` that these were "not copied" is about the port; the files themselves already sit in the tree (also copied at repo root: `engines/`, `modules/`, `solvers/`, `stores/`, `parsers/`, `unified_scraper.py`, byte-identical to `Antigravity/scraper/` for those five folders per `diff -rq`). They are unwired but physically present.

## 3. Every disabled or off-by-default feature and what enabling it does

| Feature | Switch | Effect if enabled |
|---|---|---|
| Browser tier (L4: Camoufox, Chromium/patchright with stealth script, zendriver, ~20 registry tools incl. `edge`) | `ENABLE_BROWSER_FALLBACK=true` (currently false by owner) | Walled stores get a rendered page; also turns on wall memory (plain HTTP skipped for 6 h after a wall), and harness Camoufox home-page rendering. `BROWSER_TOOL_ORDER=edge` would then run only stock Edge. |
| Headed off-screen Chrome | `BROWSER_HEADED=true` | Zendriver/selenium_driverless run windowed off-screen first |
| Sidecar solver | `CAPTCHA_SOLVER_SIDECAR_URL` | L3D delegates challenge solving to a local solver |
| NopeCHA | `NOPECHA_API_KEY`, `NOPECHA_EXTENSION_PATH` | Solves CAPTCHAs inside L4B |
| Remote browsers | `REMOTE_BROWSER_WS_URL`, `REMOTE_CDP_URL` | L4B / Scout attach to an external browser |
| Managed unblocker | `MANAGED_SCRAPER_API_KEY`, `MANAGED_SCRAPER_PROVIDER` | L6 sends URLs to a paid scraping API |
| Gemini reader | `ENABLE_GEMINI_READER` + `GEMINI_API_KEY` | Last resort: Gemini points at the price, quote must be verbatim; plausible, never "verified"; sends page excerpt to Google |
| LLM price verify | `ENABLE_LLM_PRICE_VERIFY` | Gemini may confirm/reject a doubtful price; cannot supply one |
| robots.txt | `ENFORCE_ROBOTS_TXT=true` | Disallowed paths refused, Crawl-delay used as pacing floor |
| Proxies | `PRICEHOUND_CUSTOM_PROXIES` (or HTTP_PROXY env) | Pool used for `requires_us_proxy` domains and passed to browsers |
| Third-party reader OFF | `ALLOW_THIRD_PARTY_READERS=false` | Removes L3C (it is ON by default in code, contrary to `.env.example`); the L0 Newegg resolver would still call r.jina.ai |
| Parallel browsers | `BROWSER_TOOL_PARALLEL>1` | Several browsers at once (config comment says this was worse) |
| Sidecar tools / binaries | `PRICEHOUND_TOOLS_PYTHON`, `PRICEHOUND_TOOLS_BIN` | Scrapling, Crawl4AI, Crawlee, VoidCrawl, Brimp, wreq; moli missing, katana/gospider present (discovery only) |

## 4. Comparison with Antigravity

Antigravity folders read: `pricehound/`, `pricehound_clean/` (identical scraper file list), `scraper/` (same five sub-folders as PriceHound root), `Terminal/parts/{scraper,stealth_scraper,api_scraper}`, `omni_scraper/`.

| Capability | Antigravity | PriceHound | Note |
|---|---|---|---|
| Layer chain L0A, L0, L1, L2, L2C, L2B, L3, L3B, L3C, L3D, L4, L6 | yes (cascade.py 2550 lines, sequential L4A Camoufox, L4B Playwright, L4C zendriver) | yes, plus L2D/E, L2F, 2B-extra, headed first, tool race | PH superset |
| Browser tool registry (24 tools, benchmark order, wall memory, cooldown, stagger, memory guard) | no | only PH | |
| API Miner / recipe replay (L2F) | `Terminal/parts/scraper/api_miner.py` only | in cascade | ported earlier |
| Sitemap, archive (Wayback/CDX), 2-hop discovery | `Terminal/parts/scraper/discovery/` | `sitemap_discovery.py`, `archive_discovery.py`, harness discovery | equivalent; 2-hop is a category-hop in harness |
| Wall vendor detection, wall_pages | Terminal copy | yes | same |
| Trust gate, corroboration, provenance witness | `trust.py`, `provenance` in omni (SHA-256 witness) | `trust.py`, `corroboration.py`, `provenance.py`, `price_verifier` | PH wired into every layer via `_gate` |
| Gemini reader / price verifier | `price_verifier.py` in AG; no reader | both (off) | |
| Platform JSON (VTEX, myshopify) | no | `platform_apis_extra.py` | only PH |
| Image staging, price velocity | frontend / `price_velocity_engine` | `image_staging.py` ported, `price_velocity.py` | |
| Extraction modules (opengraph/microdata, semantic buy-box, buybox marketplace, volume tiers, promotion stacking, entity disambiguator, geo inventory, depreciation, geo arbitrage, price match, sentiment, spec intel) | yes | ported verbatim into `app/antigravity_port/`, NOT wired | ported, unwired |
| `enterprise_pdp_matrix`, `universal_store_engine`, `universal_engines` | yes | not ported | overlap with `variant_matrix`, `html_product_engine` |
| Specialty store parsers (us/europe/apac/uk specialty, jiomart) | yes | not ported (unverified selectors) | deliberate |
| Solvers (2captcha, capsolver, anticaptcha, audio, DataDome, PerimeterX, OpenCV, rotate, Amazon captcha, sidecar) | yes | files present in tree, unwired | deliberately not enabled |
| FlareSolverr bridge, cf_clearance and Akamai harvesters, bot_evasion_vault, CDP stealth injector, fingerprint generator/noise/rotator, WebRTC shield, DOM trap disarmer, Brotector auditor, free proxy pool | yes | files present in `modules/`, unimported | dead |
| `smart_escalator` (classifies response then escalates to Camoufox) | yes | NOT ported | evasion-dependent (in port doc "left out") |
| `browser_pool` (profile-randomised pool + stealth init scripts) | yes | NOT ported | left out |
| `enterprise_mobile_resolvers` (spoofed `TargetApp/23.4.1 (iOS...)` app UA to retailer APIs) | yes | NOT ported | spoofed app identity |
| `ghost_pricing` (re-fetch under several browser personas; `services/ghost_pricing.py`) | yes (in pricehound/, pricehound_clean/, Archive) | NOT in `backend/app/services` (only `image_staging.py`, `price_velocity.py` matched) | not ported |
| `Terminal/parts/scraper/stealth_engine.py` (JA4 ClientHello emulation, fingerprint modelling) and `Terminal/parts/stealth_scraper` (TLS-mimicry client) | yes | not ported | evasion |
| `omni_scraper/overkill_omni_scraper.py` (Patchright pool + curl_cffi, XHR capture, variant pinning, 7-tier waterfall, SHA-256 provenance) | yes | not ported; PH has own coverage tools | live probing testbed |
| Unified SDK facade (`unified_scraper.py`: Botright, SeleniumBase UC, Nodriver, Scrapling, Patchright, stealth, Camoufox, Cloudscraper escalation) | yes | root copy plus `backend/app/scraper/unified_scraper.py`; reached only via the `antigravity_stealth` tool, which needs seleniumbase (not installed in `.venv`) | effectively dead |

Antigravity-only and NOT yet ported (all on purpose per `ANTIGRAVITY_PORT.md`): smart_escalator, browser_pool, enterprise_mobile_resolvers, ghost_pricing, stealth_engine/stealth_scraper, omni_scraper, enterprise_pdp_matrix, universal engines, specialty store parsers, jiomart. Antigravity-only and ported but not wired: the 13 `antigravity_port/` modules.

PriceHound-only: browser tool registry and benchmark, L2D/L2E/L2F, wall memory/cooldowns, api_miner, platform_apis_extra, archive/sitemap discovery, wall_vendor, gemini_reader, vat_resolver, market_view, delivery/ship signals, provenance + corroboration in the gate, coverage harness.

## 5. Structural differences

* **Store coverage method.** Antigravity: scraper tries to read every store through escalating browser/stealth layers and probe scripts (`omni_scraper` 850-store testbed, `smart_escalator`). PriceHound: a measured per-store coverage harness (`measure_store_coverage.py`, `run_overnight.py`) with per-store verdict classes (STRUCTURED_OK, VERIFIED_FEED, DOM_CORROBORATED, ID_VERIFIED, DOM_ONLY, OUT_OF_STOCK, BLOCKED, NO_PRICE...), pinned pages, and honest gaps; walled stores are reported as walled instead of forced.
* **Discovery.** PH harness order: store search API, Shopify feed, sitemap, home page (plus rendered page only if browser on), search pages, category hops, archive for `WALL_DOMAINS` (no request to the store itself). AG Terminal: sitemap, Wayback/Common Crawl, 2-hop.
* **Price verification.** PH: every layer passes `_gate` -> `trust.validate_scraped` with provenance tiers (PAGE_STRUCTURED, PAGE_DOM, OFFICIAL_API trusted; SEARCH_CARD and THIRD_PARTY_READER need identity match; SEARCH_SNIPPET never), JSON-LD/meta corroboration (agree/single/conflict), Shopify feed cross-check of DOM-only prices, optional LLM verify-only. AG: gate and provenance mostly in separate scripts (omni SHA-256 witness) rather than on one chokepoint.
* **Trust gates and honesty.** PH returns `None` ("honest gap") rather than a guess; blocked vs gap is distinguished (a browser that rendered a real page with no price is a gap, not a wall). The Antigravity layers were built toward "get past the wall".
* **Risk surface right now.** The imitation techniques that are LIVE in the current run (browser off) are: curl_cffi TLS impersonation everywhere HTTP is used, iPhone-Safari identity for walmart/ebay/tatacliq/lululemon (L2 and L0 Walmart), rnet/primp/impit retries, and the r.jina.ai third-party reader. The stealth/solver/fingerprint-spoofing browser code is present but gated off (browser tier) or off by missing keys (sidecar, NopeCHA, managed API).
