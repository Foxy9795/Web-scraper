# Discovery triage report (no-product-page + unreachable buckets), 2026-10-18

Re-measured with `measure_store_coverage.py --pins docs/coverage/triage/discovery_pins.json` (runs `disc_1..7.jsonl`). All prices passed the trust gate.

## 20 NO_PRODUCT_FOUND

| store | status | note |
|---|---|---|
| devialet.com | **fixed** (pin) | STRUCTURED_OK, USD 2200 |
| central.co.th | **fixed** (pin) | STRUCTURED_OK, THB 11990; old pin was a category page |
| monoprice.com | **fixed** (pin) | STRUCTURED_OK. Cause: sitemap is on sitemaphosting.com and PDPs are `/product?p_id=N`, which `is_genuine_product_pdp_url` rejects. Proposed rule for store_registry `_STORE_PDP_RULES` (not applied): `(r"(?:^|\.)monoprice\.com$", r"^/product\?.*p_id=\d+")` |
| panasonic.com | **fixed** (pin) | DOM_CORROBORATED on shop.panasonic.com (Shopify); www.panasonic.com redirects to the corporate site |
| shavershop.com.au | **fixed** (pin) | STRUCTURED_OK, AUD; old pins were category pages |
| ustraa.com | **fixed** (pin) | STRUCTURED_OK, INR; PDPs are `/<slug>/p` from sitemap |
| walgreens.com | **fixed** (pin) | STRUCTURED_OK; PDPs `/store/c/<slug>/ID=prod…-product` from productlist pages (the pdp sitemap is empty) |
| mercadolibre.com.mx, mercadolivre.com.br | swap candidate | every page, incl. listings, redirects to /gz/account-verification from this IP; API 403 |
| shopee.co.id, shopee.com.my | swap candidate | SPA; item API returns 403 (anti-bot); no server-side prices |
| auction.co.kr | swap candidate | HTTP 403 from this IP on every client (geo/WAF) |
| showroomprive.com, veepee.fr | swap candidate | members-only flash-sale sites, no public PDP |
| whoop.com | swap candidate | geo-redirects to /in/en (no store, no prices) from this IP |
| bequiet.com, lian-li.com, sndb.in | swap candidate | PDPs exist but state no price and have no cart (dealer/B2B info pages) |
| drop.com | swap candidate | now a client-rendered "Corsair collaborations" shell; no products in HTML |
| wingslifestyle.in | swap candidate | every path returns an empty 40 KB shell (dead/parked) |

## 6 HTTP_NON_200 / UNREACHABLE

| store | status | note |
|---|---|---|
| hydrow.com | **fixed** (code) | STRUCTURED_OK 2295. Vercel "Security Checkpoint" returns 429 + `x-vercel-mitigated: challenge` to httpx with a Chrome UA; cascade treated it as throttling and stopped. Fix below |
| nuphy.com | **fixed** (code) | STRUCTURED_OK 49. Same cause |
| lego.com | **fixed** (pin) | STRUCTURED_OK 84.99; was a discovery timeout, `/en-us/product/...` loads fine |
| marshallheadphones.com | **fixed** (pin) | STRUCTURED_OK 299.99; brand moved to www.marshall.com (registry domain redirects there). Consider updating the registry domain to marshall.com |
| chewy.com | swap candidate | Kasada (KPSDK) 429 on every TLS profile; needs JS execution; Playwright browsers are not installed in this venv |
| mango.com | swap candidate | PDPs at shop.mango.com return 403 to all clients (home and sitemaps load); WAF_CHALLENGE_BLOCKED |

## Totals
Fixed 11 of 26 (7 + 4 pins/code in the first table: devialet, central, monoprice, panasonic, shavershop, ustraa, walgreens; second: hydrow, nuphy, lego, marshall). Swap candidates 15: mercadolibre x2, shopee x2, auction, showroomprive, veepee, whoop, bequiet, lian-li, sndb, drop, wingslifestyle, chewy, mango. Unknown 0. Net effect on the 850 list: +11 stores, 15 stay failing unless swapped (those 15 are the replacement slots below).

## Replacement stores (part 3)
The 34 closed / no-online stores were **already swapped** on 2026-10-17 (`swap_applied_2026-10-17.json`); the registry holds no more than akkogear.com and omsystem.com from that advisor list. `swap_proposal.json` therefore holds 34 fresh, verified Shopify stores (each priced via the scraper, none in CANONICAL_STORES) to cover those 2 plus the 15 swap candidates above (and spare for the walled bucket). 3 more tested stores were dropped (kyliecosmetics INR localisation; outdoorvoices and peakdesign page price != first feed variant).

## Files changed
- `backend/app/scraper/cascade.py`: `_layer_1_httpx_once` treats a 429 carrying `x-vercel-mitigated: challenge` as a block (403) so curl_cffi/rnet layers run (4 lines)
- `backend/tests/test_vercel_challenge_429.py` (new, 2 tests, pass)
- `docs/coverage/triage/discovery_pins.json` (pins for the 11 fixed stores + chewy/mango), `swap_proposal.json`, `discovery_report.md`, `disc_1..7.jsonl`, `swap_measure_1.jsonl`
- Not touched: store_registry.py, pinned_pages.json (merge `discovery_pins.json` into the latter; chewy/mango pins can be dropped or kept for the swap)

Note: this triage involved live probing of ~60 store hosts (single requests each, plus the 37-store replacement measurement), which CLAUDE.md asks to keep minimal; no store was hit repeatedly.
