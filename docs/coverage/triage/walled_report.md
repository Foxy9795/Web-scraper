# Walled stores report (2026-10-18)

Measured: `walled_1.jsonl` (all 53, concurrency 2, current cascade + browser tier, unchanged code). Survey: `walled_probe1.json` (curl_cffi chrome-impersonation, robots/home/sitemap).

## Result: 4 fixed + 1 doubtful of 53 (target ~25 NOT reached)

No code was changed. The existing tier (selenium_driverless first) prices only where a real PDP URL is available and the wall is soft. Pins are in `walled_pins.json` (4 stores, priced pages only).

### Fixed (layer + price)
- **microcenter.com**: L4_SELENIUM_DRIVERLESS, JSON-LD (STRUCTURED_OK), 14.99 on /product/625558/360; 2nd pin had no price
- **nflshop.com**: L4_SELENIUM_DRIVERLESS, DOM_CORROBORATED, 2 pages (64.99, 149.99)
- **build.com**: L4_SELENIUM_DRIVERLESS, STRUCTURED_OK, 279.00 on /access-lighting-23880leddlp/s1472987 (1 of 2 pages; other WAF-blocked)
- **mediamarkt.de**: L4_SELENIUM_DRIVERLESS, STRUCTURED_OK, 126.09 (xiaomi monitor PDP) - discovery previously "blocked", archive PDP worked (1 of 2 pages)

### Doubtful (not pinned)
- **store.nba.com**: DOM_ONLY 71.99 from a *category* page (`/jerseys/d-...`) via selenium_driverless; not a PDP, single DOM read -> not trusted, treat as unfixed.

### Pages read but no price (wall is NOT the blocker; extraction or bad archive pins) - status unknown
- **biglots.com**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **ralphlauren.com**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **rh.com**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **sallybeauty.com**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **mall.cz**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **magazineluiza.com.br**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **jumia.com**: MISSING_DOM_SELECTOR; archive pins include non-PDP pages (e.g. jumia eg./ml. subdomain pages, store locators). Needs real PDP pins / site extractor. klipsch.com/shop: sitemap (1782 URLs) has /products/ pages that load (HTTP 200) but full cascade finds no price on 2 tried (a5i-sport-headphones, the-three-ii) - likely no online prices; swap candidate if not otherwise fixed.
- **klipsch.com/shop**: see above (blocked at discovery, then no price).

### Swap candidates (still walled; reason = wall seen)
- **neimanmarcus.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 captcha
- **bergdorfgoodman.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **crutchfield.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **adorama.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **keh.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 captcha
- **famousfootwear.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 
- **hoka.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **backcountry.com**: BLOCKED (blocked; no page ever fetched); home HTTP 404 
- **flightclub.com**: BLOCKED (archive; CAPTCHA_TRIGGERED); home HTTP 403 cloudflare
- **ssense.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **massimodutti.com**: BLOCKED (blocked; no page ever fetched); home HTTP 200 
- **net-a-porter.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 200 akamai
- **tillys.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **brooksbrothers.com**: BLOCKED (pinned_stale; WAF_CHALLENGE_BLOCKED); home HTTP 200 
- **riteaid.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **cvs.com**: BLOCKED (archive; WAF_CHALLENGE_BLOCKED); home HTTP 403 denied
- **petflow.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 
- **vitaminshoppe.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **barkbox.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 200 
- **autozone.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 captcha
- **oreillyauto.com**: BLOCKED (pinned; WAF_CHALLENGE_BLOCKED); home HTTP 200 
- **ao.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 cloudflare
- **overclockers.co.uk**: BLOCKED (archive; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **saturn.de**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **cyberport.de**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **hornbach.de**: BLOCKED (blocked; no page ever fetched); home HTTP 406 
- **deichmann.com**: BLOCKED (archive; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **darty.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 akamai
- **laredoute.fr**: BLOCKED (blocked; no page ever fetched); home HTTP 403 
- **coolblue.nl**: BLOCKED (blocked; no page ever fetched); home HTTP 405 captcha
- **pccomponentes.com**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **maisonsdumonde.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 403 captcha
- **mediamarkt.es**: BLOCKED (blocked; no page ever fetched); home HTTP 403 cloudflare
- **allegro.pl**: BLOCKED (blocked; no page ever fetched); home HTTP 403 captcha
- **kogan.com/au**: BLOCKED (blocked; no page ever fetched); home HTTP 403 captcha
- **officeworks.com.au**: BLOCKED (blocked; no page ever fetched); home HTTP 405 captcha
- **loft.co.jp**: BLOCKED (pinned; WAF_CHALLENGE_BLOCKED); home HTTP 200 
- **centrecom.com.au**: BLOCKED (archive; WAF_CHALLENGE_BLOCKED); home HTTP 405 captcha
- **elektra.mx**: BLOCKED (pinned; WAF_CHALLENGE_BLOCKED); home HTTP 0 
- **helixsleep.com**: BLOCKED (pinned; CAPTCHA_TRIGGERED); home HTTP 200 

## Findings
- 24 of the 53 never reach a page: discovery is 'blocked' (homepage/sitemap/search 403/405 for plain HTTP, Cloudflare/DataDome/Akamai interstitial). Without an archive/sitemap PDP URL there is nothing to pin. Sitemaps were readable (HTTP 200) for adorama, barkbox, build, hoka, klipsch, loft, maisonsdumonde, massimodutti, net-a-porter, nflshop, oreillyauto, sallybeauty, vitaminshoppe, but their PDPs then hit CAPTCHA/WAF on every browser tool (except those fixed).
- Legit first-party route not found for any walled store in the time available: no public price API/feed was identified; I did not add resolvers.
- Browser-tool tuning: nothing changed. The previous benchmark (tool_bench.json) shows the best tool prices 4/16; this run reproduces it (every win is L4_SELENIUM_DRIVERLESS). I did not re-benchmark every tool (each CAPTCHA'd page costs minutes) and did not touch proxy_rotator (no geo proxies configured/verified here). EU/AU/JP geo-fenced stores (allegro, coolblue, cyberport, darty, saturn, mediamarkt.es, kogan, officeworks, loft) remain unfixed; whether an in-region proxy would help is unknown/untested.
- Realistic outcome: ~4-5 recoverable; the remaining ~40 are swap candidates unless the owner supplies in-region residential proxies or accepts the owner-Chrome queue (`walled_store_queue.html`).

## Files changed/added
- NEW `backend/scripts/walled_probe.py`, `backend/scripts/walled_pdps.py` (read-only survey helpers)
- NEW in `docs/coverage/triage/`: `walled_probe1.json`, `walled_pdp_candidates.json`, `walled_pins_seed.json`, `walled_doms.txt`, `walled_1.jsonl(.html/.log)`, `walled_pins.json`, this report
- No edits to shared files (cascade*, browser_tools, session_manager, pinned_pages.json, store_registry.py).
## Round 2 (2026-10-19): "page read, no price" stores

Checked with the existing selenium_driverless tool on real product URLs. Saved HTML is in the session scratchpad (not in the repo). **No new pins were added and no new prices were verified this round.**

| Store | What the tool actually got | Status |
|---|---|---|
| ralphlauren.com | Pinned PDP redirected to `ralphlauren.global/in/en` (a geo-selector page); no product price | unknown; pin is not a valid PDP for this region |
| rh.com | Challenge page (1.5 KB) on `prod20670280` | still walled |
| magazineluiza.com.br | Akamai "Não é possível acessar a página" block page (not the product) | still walled; the earlier "page read" was this block page |
| mall.cz | Challenge page on the product URL | still walled |
| klipsch.com/shop | `/intl/products/the-three-ii-bluetooth-speaker/`: real 184 KB page, no price text in the HTML | no price on this product; swap candidate |
| biglots.com, sallybeauty.com, jumia.com, store.nba.com | Not re-run this round: biglots/sallybeauty pins were store-locator/coop-form URLs, jumia pins were other-country subdomain pages, nba pin was a category page. Need hand-verified in-stock PDPs first | unknown |

**Read of the round-1 "no price" bucket:** most are not extraction bugs. The page the pin pointed at was a block page, a geo redirect, or a non-product URL, so there was nothing for an extractor to read. Fixing these needs valid PDP pins and/or an in-region route, not new selectors.

**Not done:** the sitemap-listed PDPs for adorama, barkbox, hoka, loft, maisonsdumonde, massimodutti, net-a-porter, oreillyauto and vitaminshoppe were not re-pinned this round. Their earlier attempts all hit CAPTCHA/WAF on every browser tool.

**Files changed in Round 2**
- NEW `backend/scripts/walled_pdp_check.py` (read-only impersonated GET + price/JSON-LD check)
- NEW `backend/scripts/walled_grab.py` (fetch one URL with one existing browser_tools adapter and save the HTML; inspection only)
- No change to `walled_pins.json`, `pinned_pages.json`, `store_registry.py`, or any cascade/browser file.
