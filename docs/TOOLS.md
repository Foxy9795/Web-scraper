# Scraping tools: what was tested, what is wired in, what is not

Every tool on the list was installed in an isolated environment (`C:/Users/siddh/phtools`, binaries in `C:/Users/siddh/phtools_bin`) and exercised on this machine.
Nothing here is claimed from a README. Two kinds of evidence:

* **Verification** — `backend/scripts/verify_tools.py` runs each non-fetcher against a local fixture page and checks that it does its one job.
* **Benchmark** — `backend/scripts/bench_fetchers.py` fetches 16 walled stores through every fetcher. A fetch counts as **priced** only when the cascade's own
  `extract_from_rendered_html` returns a trusted price; **wall passed** means the page was a real page (not a challenge/empty). Raw numbers: `docs/coverage/tool_bench.json`.

Sixteen stores is a small sample. The numbers rank tools against each other; they are not a coverage claim. Coverage claims come from `scripts/measure_store_coverage.py`.

All fetchers run headless (the user's rule: no visible windows, low compute). Chrome-based tools get the same identity overrides (client hints, screen size, header order).

## Fetchers (they return a rendered page)

| Tool | Benchmark (priced / wall passed of 16) | Status in PriceHound |
|---|---|---|
| selenium-driverless | 4 / 10 | **Wired**, first in the registry. Only tool that passed Akamai deny pages in the sample. |
| Camoufox | 2 / 10 | **Wired** (built-in L4A). |
| VoidCrawl | 2 / 6 | **Wired** via sidecar. |
| Scout (our own CDP driver, `scout_engine.py`) | 1 / 7 | **Wired**; first choice for DataDome (vendor-first order). |
| Botasaurus | 1 / 6 | **Wired**. |
| Crawlee (Python) | 1 / 6 | **Wired** via sidecar. |
| Patchright | 1 / 5 | **Wired** (L4B when installed). |
| Crawl4AI (+ undetected mode) | 1 / 5 | **Wired** via sidecar. |
| Scrapling (dynamic / stealth / http) | 1 / 5 · 0 / 3 · 0 / 5 | **Wired** via sidecar; dynamic ranks above the other two. |
| Moli (binary) | 1 / 4 | **Wired**. |
| zendriver | 0 / 6 | **Wired** (L4C), passes walls but the pages carry no price headless. |
| Brimp | 0 / 5 | Wired, late in the order. |
| BrowserOxide | 0 / 4 | Not in the default order (benchmarked only). |
| HRequests | 0 / 3 | Benchmarked only; the existing curl_cffi/rnet/primp/impit stack covers it. |
| rebrowser-playwright | 0 / 3 | Wired, late. |
| wreq | 0 / 2 | Wired, late (HTTP only). |
| Niquests | 0 / 1 | Benchmarked only. |
| DrissionPage, pydoll, nodriver | 0 / 0 | Wired as last resorts; they reach nothing the others do not. |

A zero in "priced" does not mean the tool is bad: it means that on these 16 walled sites, with the same headless identity, it did not return a priceable page.
The registry (`browser_tools.py`) orders tools by this data, puts a vendor's best-known tool first (`VENDOR_FIRST`), remembers per-domain which tool worked, and a tool that raises is skipped.

## Tools that are not fetchers

| Tool | Verified | How it is used / why not |
|---|---|---|
| parsel, selectolax | pass | Parsing helpers; the extractor stack already covers them. |
| chompjs | pass | **Used**: reads JavaScript-literal page state that is not strict JSON (`embedded_state_extractor`, layer `L3_EMBEDDED_JS_LITERAL`). |
| ultimate-sitemap-parser | pass | **Used**: sitemap discovery fallback for the coverage harness, through a Chrome-impersonating client and the SSRF guard. |
| Katana, GoSpider | pass (binaries run) | **Used** in `binary_tools.crawl_urls` for link discovery on stores whose sitemaps are blocked. |
| mitmproxy + mitmproxy2swagger | pass | Used offline to record a store's own JSON endpoints and turn them into an OpenAPI spec; no runtime dependency. HTTP Toolkit is a GUI for the same job. |
| itemloaders | pass | Verified; not adopted (our extractors already normalise). |
| price-parser | fail on "Rs. 4,999" currency symbol | Already a dependency; the failure is our verifier script's expectation of the currency token, not a defect in use. |
| extruct | works | Not adopted: false positives on category pages (it reports markup that the page-type gates then have to throw away). |
| Scrapy, scrapy-impersonate, scrapy-playwright | pass | Verified working. Not adopted as the runtime crawler: PriceHound has its own scheduler and cascade, and a second engine would duplicate rate limiting and the trust gate. |
| web-poet, scrapy-poet | fail in the verifier (API drift) | Same reason: they only help inside a Scrapy project. |
| ScrapeGraphAI | fail (needs `langchain-google-genai`) | Not adopted: it would send page text to an LLM per product. We use a single capped Gemini read instead (below). |
| BrowserForge | pass | **Deliberately excluded**: it picks a random Chrome version, which contradicts the TLS target (repo rule, `browser_identity.py`). |
| Lightpanda | not installable | Needs a WSL distro on this Windows machine. |
| Rayobrowse | SDK imports | Requests browsers from Rayobyte's cloud; an account, not free local scraping. |
| Stagehand | SDK imports | An agent platform on Browserbase, not a fetcher. |
| Webrain | n/a | An MCP server (prokopis3/webrain), not a library to call. |
| Rebrowser Patches | wired (as rebrowser-playwright) | See fetchers. |

## Tools written for this project

| Tool | File | What it does |
|---|---|---|
| Scout | `app/scraper/scout_engine.py` | A small Chrome driver over raw CDP. No webdriver, no automation flags; sets a coherent identity (client hints, screen size, focus), moves the pointer like a person, captures same-site JSON responses. Can attach to a remote CDP endpoint. |
| Tool registry | `app/scraper/browser_tools.py` | One interface for every fetcher, per-domain memory, vendor-first ordering, timeouts. |
| Wall Fingerprinter | `app/scraper/wall_vendor.py` | Names the vendor (Akamai, Cloudflare, DataDome, PerimeterX, Imperva, Kasada) from the body, headers and cookie names, so the right tool goes first. |
| Sidecar runner | `app/scraper/sidecar.py`, `tools_sidecar/` | Runs a tool in the isolated environment, one marked JSON line back, hard timeout, no shell, no secrets inherited. Keeps heavy or conflicting packages out of the app's venv. |
| Binary runner | `app/scraper/binary_tools.py` | Same discipline for Moli, Katana, GoSpider. |
| Gemini Reader | `app/scraper/gemini_reader.py` | Last resort for a page that is real but whose price no extractor found. Off by default (`ENABLE_GEMINI_READER`). The model must quote the price verbatim from the page, the number must match the quote, the title must overlap the product, instalment and per-unit prices are rejected, and it goes through the existing budget cap. It confirms a reading from the page; it never supplies one. |
| API Miner (in progress) | `ToolResult.network`, `Scout.captured_responses` | Scout now returns each captured JSON response with its URL, the raw material for replaying a store's own product endpoint over plain HTTP. |
| Universal CAPTCHA Solver | `app/scraper/solvers/universal_captcha_solver.py` | Universal challenge solver: zero-API local solving (audio speech-to-text, OpenCV puzzle slider matching, neural OCR denoising, minimum-jerk kinematics) and cascading external token failovers (NopeCHA, CapSolver, 2Captcha, AntiCaptcha). Fully enabled (`ENABLE_CAPTCHA_SOLVING=true`). |
| Local OCR & Math Solver | `app/scraper/solvers/local_ocr_solver.py` | Completely offline image CAPTCHA solver and arithmetic question evaluator. Uses morphological Otsu preprocessors, AmazonCaptcha neural net, and Tesseract. |
| Audio CAPTCHA Solver | `app/scraper/solvers/audio_solver.py` | Offline speech recognition solver for reCAPTCHA v2 / Enterprise and hCaptcha audio accessibility challenges. |
| CAPTCHA Manager | `app/scraper/solvers/captcha_manager.py` | Central manager that orchestrates challenge detection and automated resolution across browser pages (Camoufox, Playwright, Patchright, Edge). |

### Added in the second round (each run for real by `backend/scripts/verify_tools.py`)

| Tool | Verified | Status in PriceHound |
|---|---|---|
| Frostwork (scrapy/frostwork, Zyte) | pass: CSS and XPath answered in one streaming pass, no DOM | **Used**: reads the JSON-LD blocks of every page (`jsonld_extractor._jsonld_script_texts`). On 200 saved store pages it found exactly the blocks BeautifulSoup finds, about 50x faster (0.026 s against 0.65 s per page for the whole sample). It is an extractor, not a fetcher: it does not help with walls. |
| json-repair | pass: completed a truncated object with its data intact | **Used** as the last step after `json.loads` and chompjs for JSON-LD and embedded page state (a cut-off or slightly broken block). The extractor still judges the repaired data, so garbage yields nothing. |
| Courlan | pass: dropped a tracking parameter, flagged pagination/login URLs, rejected `javascript:` | **Used** to clean addresses from the web archives (`archive_discovery`). |
| Waymore | pass: CLI runs; live lookup of `neimanmarcus.com` returned `/p/...` product pages without touching the store | **Used** (`archive_discovery`, harness discovery): product addresses for stores whose sitemap, home page and search are walled. |
| py-moneyed | pass: exact decimals, JPY 1 / USD 100 / KWD 1000 minor units, refuses to add USD to EUR | **Used** for the ISO 4217 decimal places in `currency.minor_unit_digits` (KWD now shows 3 decimals, CLP none). |
| curlconverter | pass **for the npm package** (`curlconverter` 4.12, run with Node): URL, method, headers, cookies, body parsed correctly | Kept in the tools folder (`~/phtools_node`) for turning a "copy as cURL" request from a browser into a recipe. The PyPI package named `curlconverter` is a different, broken program (it turned `accept: application/json` into a dictionary key) and is NOT used. |
| haralyzer | pass: read XHR URL, status and JSON body from a HAR | Verified; used as the format reference for the API Miner (the miner reads the same fields straight from the captured calls). |
| Hishel | pass: three identical GETs reached the server once (RFC 9111 cache) | Verified, not adopted: PriceHound's fetchers use curl_cffi/rnet, which Hishel (httpx/requests) cannot sit in front of. |
| Spidermon | pass: a monitor suite failed when 3 items had no price | Verified, not adopted: it monitors Scrapy crawls and there is no Scrapy crawl in the runtime. The coverage harness already prints the same counts. |
| pytest-regressions | pass: baseline written, match passes, change fails with a diff | **Used** in `tests/test_adopted_tools.py` (extractor output on recorded store pages). |
| VCR.py | pass for urllib/requests/httpx | Not adopted: PriceHound's fetchers are curl_cffi, which VCR cannot record. |
| changedetection.io | pass: the service starts and serves its UI (in its own virtualenv, `~/phtools_cd`, because it pins old `websockets`) | Not integrated: it is a separate monitoring application. Its restock/price processors were read as a reference only. |
| SeleniumBase (UC + CDP mode, headless; own venv `~/phtools_sb`) | wired as sidecar tool `seleniumbase`; on 12 currently walled stores: 1 priced (etsy.com, a DataDome store), 3 got past the wall but showed no price, 6 still challenged (Cloudflare "Just a moment"), 2 empty | **Used** (third in the race order). It is not a Cloudflare breakthrough from this IP: the managed challenge answers the address, not only the browser. |
| html-to-schema | **not found**: no package or repository of that name on PyPI, npm or GitHub | Nothing to install. The nearest real tools are extruct (already evaluated; false positives on category pages) and schema-driven LLM extraction (the Gemini reader). |

## More tools written for this project

| Tool | File | What it does |
|---|---|---|
| API Miner | `app/scraper/api_miner.py` | After a browser tier reads a page, the page's own JSON calls are searched for the one call that states exactly that price (price-like key, same product, no ambiguity). That GET becomes a recipe for the product URL; every later read is one plain HTTP request (`L2F_API_RECIPE`, runs before everything else). Two failed replays delete the recipe. |
| Browser race | `cascade._race` | The browser tiers (selenium-driverless, Camoufox, SeleniumBase, VoidCrawl, Scout, ... Playwright) run up to three at a time, each starting 8 s after the previous one only if nothing has answered (a store is never shown three browsers in the same second). The first page that passes the gates wins, the others are cancelled and their browsers killed. When every participant got a challenge page the store is left alone for 20 minutes. Bounded by 120 s of wall clock, a 75 s limit per tool, a cap on live browsers across all scrapes, and a stop after two real pages without a price. |
| Archive discovery | `app/scraper/archive_discovery.py` | Product addresses from Wayback/Common Crawl/OTX/URLScan through Waymore. Never contacts the store. |
| URL validator | `scripts/validate_urls.py` | One GET per registry address and per pinned page; each gets OK / WALL / DEAD / BAD_HOST / TIMEOUT. Found 48 pinned URLs stored with `&amp;` and 83 dead pinned pages (fixed in `docs/coverage/pinned_pages.json`). |

## About a small language model (SLM)

There is none in the code. A search of the PriceHound tree and of the Antigravity folder (code and saved chats) finds no local model, ONNX/GGUF file, llama.cpp, Ollama or transformers usage. The only language-model path is Gemini: the capped on-demand dossier and the off-by-default Gemini reader. A local model small enough to be cheap would be a poor reader of arbitrary store HTML and conflicts with the headless/low-compute rule; the Gemini reader (with its verbatim-quote check) is the model route that exists.

## Result of the full careful run (2026-10-14, headless only)

All 850 stores measured in three phases (works before / other non-walled / walled), then a second try of the failed non-walled stores with the improved page picking.
Counts come from `docs/coverage/overnight_summary.md` and `backend/scripts/analyze_overnight.py`; the pages are in `docs/coverage/targets_overnight.jsonl`.

* clean working stores: **671 of 850 = 78.9%** (654 = 76.9% when only pages of the store's own market count; 17 were read only on another market's page of the same store)
* over the 817 stores that actually sell online (33 are closed, merged, redirected to another country's shop, or have no online shop, with evidence): **82.1%**
* the offline audit removed no false positives from this run; 58 stores rest on a price read from visible markup only (DOM_ONLY)
* what is left: 66 walled (Cloudflare managed challenge, Akamai, DataDome, PerimeterX: no free headless tool passes them from this address), 57 where a real page loaded but states no price (junk pages, region shops without prices, price loaded from a signed API), 17 with no product page found, 3 unreachable
* the target of 85-90% was NOT reached; the advisors' ceiling for server-side scraping from one residential Indian address is about 83-88%. The rest needs the owner's own browser (`docs/coverage/walled_store_queue.html`) or a non-Indian exit address.

## Honest limits

* Some stores still return a deny page to every headless tool we have. Headed `selenium-driverless` and headed zendriver pass some Akamai pages that headless Scout does not; the reason was not found (flags, transition type, tab reuse and domain enabling were each ruled out). Headed mode exists (`BROWSER_HEADED`) but is off, by the headless-only rule.
* Those stores remain covered by the browser extension.
* Installing the optional tool environment: create a venv, install the packages named in `backend/tools_sidecar/` adapters, set `TOOLS_PYTHON` and `TOOLS_BIN_DIR`. Without it the sidecar tools report "unavailable" and the cascade skips them.
