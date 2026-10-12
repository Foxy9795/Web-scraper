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

## Honest limits

* Some stores still return a deny page to every headless tool we have. Headed `selenium-driverless` and headed zendriver pass some Akamai pages that headless Scout does not; the reason was not found (flags, transition type, tab reuse and domain enabling were each ruled out). Headed mode exists (`BROWSER_HEADED`) but is off, by the headless-only rule.
* Those stores remain covered by the browser extension.
* Installing the optional tool environment: create a venv, install the packages named in `backend/tools_sidecar/` adapters, set `TOOLS_PYTHON` and `TOOLS_BIN_DIR`. Without it the sidecar tools report "unavailable" and the cascade skips them.
