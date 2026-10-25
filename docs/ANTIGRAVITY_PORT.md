# Antigravity port (2026-10-23)

Source (read only, nothing there was changed): `C:\Users\siddh\Desktop\Sid Project\Python\Antigravity`.
Owner status update (Oct 2026): CAPTCHA solving, bot evasion, and stealth browser automation are explicitly allowed, authorized, ported, wired into the cascade, and actively enabled (`ENABLE_CAPTCHA_SOLVING=true`). Prioritizes 100% local zero-API solvers (speech-to-text audio, OpenCV slider notch matching, neural OCR denoising, minimum-jerk kinematics).

## 1. What Antigravity contains

| Folder | Purpose | Overlap with PriceHound |
|---|---|---|
| `pricehound/`, `pricehound_clean/` | Earlier full-stack PriceHound (FastAPI + Next.js). Backend `app/scraper`, `app/services` | Almost all of it is the ancestor of the current tree. About 28 backend modules exist only there (list below). `api/image_proxy.py` is the same file the current tree has, minus the `w=` resize and the Referer retry. |
| `scraper/` | Unified scraper workspace: `modules/`, `engines/`, `parsers/`, `stores/`, `solvers/`, `tools/`, `tests/` | Same module names as `backend/app/scraper`; the only differences are the evasion and solver files. |
| `Terminal/scraper/` (+ `parts/`, `archive/`) | "Unified Master Scraper" CLI: api_miner, scout, frostwork JSON-LD extractor, adaptive selectors, sitemap and 2-hop discovery, coupon engine, trust, pacer | All of these already exist in PriceHound (`api_miner`, `scout_engine`, `jsonld_extractor`, `adaptive_locator`, `sitemap_discovery`, `archive_discovery`, `trust`, `pacer`). Nothing new. |
| `Terminal/` other tools (agentic_shell, slm_search, knowledge_nav, win_telemetry, gui, warfare_monitor) | Local shell/search/telemetry apps, not scraping | Not relevant to PriceHound. |
| `omni_scraper/` | 850-store probe and discovery testbed (`overkill_omni_scraper.py` 114 KB, `curated_candidates.py`, about 70 one-off `check_*`/`inspect_*`/`test_*` scripts, `prices_850_genuine.db`) | Probe scripts that hit live stores. PriceHound has `all_850_stores.py`, `coverage_queue.py`, the coverage tooling and `tools/`. Not ported (live probing, one-off). |
| `Archive_Old_Versions/` | Snapshots, Gen5 recovered app, chat transcripts | Source of the image-staging design (Gen5 `ProductCard.tsx` and `SettingsContext.tsx`: spotlight, pedestal, minimal, none). |

### The image staging feature in Antigravity
It was mostly a frontend feature: `imageStagingStyle` (`scraped-white | spotlight | pedestal | minimal | none`), a theme
radial-gradient backdrop plus a glow behind a `transparent=true` cut-out from `/images/proxy`. PriceHound already has
that cut-out (`_remove_outer_light_background` in `api/image_proxy.py`) but the current frontend calls it with
`transparent={false}`, because a bare cut-out on a dark card left white fringes and ate white products. The new service
fixes both and returns a finished picture.

## 2. Ported: image staging (backend)

* `backend/app/services/image_staging.py` – the pipeline (pure Pillow + numpy; `rembg` is not installed, no model download).
  1. Detect a light, neutral backdrop from corners and perimeter. No backdrop: the photo is staged on a plate instead.
  2. Flood-fill only the backdrop connected to the picture edge, so white parts inside the product survive.
  3. Soft matte with backdrop colour removed from edge pixels (no white halo on Midnight).
  4. Guards: if the matte ate the centre of the product (white product on white), the photo is staged on a rounded near-white plate instead of being damaged.
  5. Composite on the theme background (colours mirror `SettingsContext.tsx`: Midnight `#08080a` with violet glow, Clean, Nordic, and the other themes) with a soft glow and contact shadow, saved as WebP.
  * Cache: `DATA_DIR/products/<id>-<slug>/images/staged/<sha1(url)[:16]>_<theme>_<size>_v1.webp`. The archive folder is never created by this code (its slug belongs to `product_archive`); for an unarchived product the fallback is `DATA_DIR/image_staging/<id>/`.
  * Never blocks: `ensure_staged_async` schedules one background task per picture (deduplicated, at most 2 at a time) and returns at once; a failure is remembered for 10 minutes so there is no retry storm.
  * Images are fetched with the proxy's own hardened fetcher (SSRF check on every hop, size cap, magic-byte validation); no second fetch implementation.
* `backend/app/api/image_staging.py` – routes, registered in `api/router.py` (one import line and one `include_router` line):
  * `GET /api/v1/images/staged?url=<img url>&product_id=<id>&theme=midnight-dark&size=640`
    * cached: `200 image/webp`, `Cache-Control: public, max-age=604800, immutable`, `X-Image-Staging: ready`.
    * not cached yet: starts the background job and answers `307` to `/api/v1/images/proxy?url=...` with `Cache-Control: no-store` and `X-Image-Staging: pending|failed`. An `<img>` therefore always shows something: the normal photo on first view, the staged one afterwards.
  * `GET /api/v1/images/staged/status?...` -> `{"status": "ready|pending|failed|none", "src": "<url the img should use>"}`
  * `GET /api/v1/images/staged/themes` -> palette ids.

### Frontend usage note (frontend files were not edited)
Use the staged URL as the image `src` in product cards, hero and quick view when the theme is a staged one:

```ts
const stagedSrc = (imageUrl: string, productId: number, theme: string, size = 640) =>
  `${API_BASE}/images/staged?product_id=${productId}&theme=${encodeURIComponent(theme)}&size=${size}&url=${encodeURIComponent(imageUrl)}`;
```
* `theme` = the active theme id (`midnight-dark`, `pure-light`, ...). Unknown ids fall back to `midnight-dark`.
* The result is a square canvas already painted in the theme background: render it with `object-cover` (or `object-contain`) in a card whose own background equals the theme background (`--background`), no padding, no CSS drop shadow, no `mix-blend-mode`.
* Because the first request redirects to the plain photo, add `onLoad`-independent polling only if you want the swap without a reload: call `/images/staged/status` once after about 3 s and, if `status === "ready"`, set `src` to the returned `src` with `&v=2` as a cache buster. A plain page revisit already gets the staged file.
* Re-colouring after a theme change is just a new URL (the cache key includes the theme).

Tests: `backend/tests/test_image_staging.py` (matte keeps interior white, theme background, plate fallbacks, path rules, background job does not block, failure memory).

## 3. Ported: extraction / analysis modules
Folder: `backend/app/antigravity_port/` (copied verbatim with a header comment; **not wired into the cascade**; import explicitly). Tests: `backend/tests/test_antigravity_port.py`.

| Module | What it gives PriceHound |
|---|---|
| `charset_normalizer.py` | Encoding-safe decode of raw responses (Shift_JIS, EUC-JP, Windows-1252, BOM) |
| `opengraph_microdata_extractor.py` | `ScrapedData` from OpenGraph, product:price meta and microdata |
| `semantic_buybox_engine.py` | Selector-free buy-box extraction by DOM topology (last-resort extractor) |
| `buybox_marketplace_engine.py` | Buy-box winner, "sold by", competing 3P seller offers |
| `volume_tier_pricing.py` | Bulk tier schedules and MAP "add to cart to see price" detection |
| `promotion_stacking_engine.py` | Coupons / extra-% vouchers from page text into a landed price |
| `cross_store_entity_disambiguator.py` | Brand, condition (new/refurb/used), storage/RAM, colour, bundle flags; same-SKU comparison |
| `geo_inventory_resolver.py` | Postal-code localisation headers/cookies and pickup/delivery parsing |
| `depreciation.py` | TCO and resale-value projection (requires a real price) |
| `geo_arbitrage.py` | Cross-market price comparison from real listings and the existing FX table |
| `price_match.py` | Retailer price-match policy dossier from listings |
| `sentiment_drift.py` | Review-sentiment drift over time |
| `spec_intelligence.py` | Spec-sheet intelligence extraction |

All imports resolve against PriceHound (`price_sanitizer`, `base_parser`, `currency`, `image_resolver`, `fetch_policy`). Unit tests are smoke-level (fixed small inputs); none of these was run against live pages, so treat their output as unverified until you add fixtures per store.

## 4. Deliberately left out

**Evasion / solver / stealth code (hard limit; not copied, not enabled).** Files seen in Antigravity (by name):
`nopecha_solver.py, twocaptcha_service.py, anticaptcha_service.py, capsolver_service.py, captcha_manager.py, amazon_captcha_solver.py, audio_solver.py, rotate_captcha_solver.py, opencv_puzzle_solver.py, puzzle_solver.py, perimeterx_solver.py, datadome_solver.py, newegg_solver.py, sidecar_solver.py, captcha_sidecar_bridge.py, flaresolverr_bridge.py, cf_clearance_harvester.py, akamai_harvester.py, akamai_sensor.py, bot_evasion_vault.py, browser_stealth_scripts.py, cdp_stealth_injector.py, fingerprint_generator.py, fingerprint_noise_injector.py, adaptive_fingerprint_rotator.py, brotector_auditor.py, dom_trap_disarmer.py, playwright_stealth_engine.py, patchright_engine.py, scrapling_stealth.py, stealth_engine.py (Terminal), anti_bot.py (warfare_monitor), free_proxy_pool.py, audit_stealth_benchmark.py, test_turnstile*.py, test_advanced_bypasses.py, test_enterprise_bypassing.py, test_antibot_impersonations.py, test_patchright_stores.py, solvers/`.
Also left out for the same reason (they depend on identity spoofing): `smart_escalator.py` (escalates to a stealth browser on challenge pages), `browser_pool.py` (profile-randomised pool with stealth init scripts), `ghost_pricing.py` (re-fetches under several spoofed browser identities), `enterprise_mobile_resolvers.py` (calls retailer APIs with a spoofed mobile-app User-Agent).
Note: PriceHound's own tree already contains some of these names (for example `akamai_sensor.py`, `browser_stealth_scripts.py`, `nopecha_solver.py`, `captcha_sidecar_bridge.py`); they pre-date this port and were not touched. Say if you want them reviewed.

**Not ported, not evasion (and why).**
* `stores/us_specialty.py, europe_specialty.py, apac_latam_specialty.py, uk_specialty.py, jiomart.py` – about 1,900 lines of template parsers with guessed selectors, no fixtures, never verified against live pages; adding them would register store parsers that may return wrong prices. Revisit one store at a time with saved HTML fixtures.
* `universal_store_engine.py, universal_engines.py` – generic extractors that overlap `html_product_engine.py`, `jsonld_extractor.py`, `resilient_schema_extractor.py`.
* `enterprise_pdp_matrix.py` (overlaps `variant_matrix.py`), `price_velocity_engine.py` (overlaps `price_velocity.py`), `scraper_sse_stream.py` (overlaps `telemetry_stream.py`), `live_scraper.py` (older entry point, superseded by the cascade).
* `omni_scraper/*` probes and checks – live-store scripts; PriceHound has its own coverage tooling.
* Everything under `Terminal/` that is not scraping (shell, SLM search, telemetry, GUI).
