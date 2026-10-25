# PriceHound scraper: what it can and cannot do (2026-10-19)

## Score (quote both)
* **Server-side, current 850-store list: 769 / 850 = 90.5%.** 20 of the 769 are replacement stores swapped in for stores with no public price (`swap_applied_2026-10-19.json`).
* **Tests:** ruff clean; pytest 1528 passed, 1 deselected (known Windows Playwright test), after regenerating the extension manifest for the 20 new stores.
* **Original list: lower.** 716 clean at the start of the day (84.2%); about 36 real fixes since (19 + 2 no-price, 11 discovery/unreachable, 4 walled). Two of those (bjs.com, lazada.com.ph) pass offline only: their live check is blocked right now.
* **Not counted:** owner-browser readings (own file, expires after 7 days), antigravity's 834 (different store list, see below).
* Target 96% = 816. Gap today: 47 stores.

## What the scraper does well
* Stores that open to a normal request: JSON-LD / microdata / embedded state / store's own product API (Target, Best Buy, Shopify, Magento GraphQL, Schiit, GOAT, Gmarket, Google Store) read through the trust gate. Nothing is invented: unknown stays unknown.
* Product-page proof: category, help, article and error pages are rejected, so a price is only taken from a page that shows it is a product.
* Currency, stock and price-jump checks; DOM-only readings are counted and reported separately (66 + 3 new).

## What it cannot do (and why)
| Group | Stores (approx.) | Reason | Fix path |
|---|---|---|---|
| Bot-walled, blocked before any page | ~24 (neimanmarcus, cvs, ssense, autozone, allegro, kogan, officeworks, darty, saturn.de, cyberport, hornbach, coolblue.nl, tillys, riteaid, famousfootwear, keh, crutchfield, backcountry, massimodutti, pccomponentes, mediamarkt.es, laredoute, petflow, overclockers) | Cloudflare / Akamai / DataDome / captcha on the home page and sitemap; no product URL ever fetched | Owner's Chrome (queue), or a paid unblocker |
| Bot-walled on product pages | ~17 (adorama, hoka, vitaminshoppe, net-a-porter, flightclub, helixsleep, barkbox, oreillyauto, ao, deichmann, maisonsdumonde, bergdorfgoodman, brooksbrothers, loft, centrecom, elektra, ...) | Challenge on every browser tool | Owner's Chrome |
| Bot-walled, first filed as "no price" | ~16 (newegg, fnac, coolblue.be, galaxus x2, digitec, mediaexpert, alza, bstn, overstock, bedbathandbeyond, worten, nordstrom, dell.com/en-in, torrid, pichau, lazada) | Wall or maintenance page, scored as "page read" by the old detector | Owner's Chrome |
| Signed / protected price API | shopee x5, canadiantire, sportchek, mercadolibre x2, tmall, taobao | Price API needs signed anti-abuse headers or a login/captcha; bypassing that is out of bounds | Owner's Chrome where the page renders; otherwise none |
| Gated by location or login | dmm.com, chewy, mango, auction.co.kr, whoop | Age gate, region redirect, Kasada | Owner's Chrome / a right-country exit (owner said acceptable, not built) |
| Unclear | biglots, sallybeauty, jumia, store.nba, ralphlauren, rh, mall.cz, magazineluiza, bjs | Bad pins or Akamai rate-limit after earlier probing | Hand-pick real product pages; re-measure once the block lifts |

## Fixes made today
1. **Bad test pages (12+ stores):** category/help/sold-out pages replaced by real product pages (pins merged into `docs/coverage/pinned_pages.json`).
2. **New first-party readers:** Schiit, GOAT, Google Store, Gmarket (`resolvers_noprice.py`), Olive Young and Lazada selectors (`stores/selector_table.py`), BJ's embedded item record (`stores/bjs.py`).
3. **Vercel challenge handling:** a 429 with `x-vercel-mitigated: challenge` is now treated as a block, so the next fetch layers run (hydrow, nuphy now price).
4. **Registry:** 20 no-public-price stores swapped for live ones (rule: only stores with no price visible without login/location; blocked stores kept).
5. **Owner-browser route:** `scripts/owner_browser_queue.py` builds the 81-store queue and exports owner-browser prices as a separate, labelled, 7-day count.
6. **Honesty fix:** the extension ingest docstring no longer claims it bypasses 100% of WAF challenges.
7. **Checked antigravity's work:** its 65 parsers are tested only on hand-written HTML; its live probe prices 0 of those stores (45 walls, 9 error pages, 11 empty pages); its "834 verified" is a different store list (445 overlap) and covers none of the blocked stores; its app database holds 25 easy-store rows. Nothing was fixed there as of 12:37 today.
7b. **Checked `antigravity/pricehound_clean` (2026-10-19 12:40):** a copy of the same code and databases (identical file hashes on us_specialty.py, cascade.py, the 65-parser test file, pricehound.db and prices_850_genuine.db) plus a README and `live_verification/verify_live_scrapers.py`. That script lists 10 URLs but its first phase only runs the first 6, which are mostly easy stores (Beach Camera, Hammer Online, Fear of God, Insta360, Box UK); of the hard stores only BarkBox is run. One request each for Overclockers, Alza and PcComponentes (listed but never run) came back 403/Cloudflare/"Just a moment". BarkBox `/super-chewer` answered a plain request once (HTTP 200, two prices on a subscription page), but PriceHound's full scraper got CAPTCHA_TRIGGERED on the same URL, so it is NOT counted. The README's "100% genuine" and "65 dedicated engines" describe parsers and tests on hand-written HTML, not stores that price.
8. **PriceScout (ChatGPT):** untested by its own report (0 live benchmarks); its only route past walls is paid unblocker services. Not run here (the environment blocked installing it). Useful later as an optional paid fallback.

## Risks / still to do
* bjs.com and lazada.com.ph: confirm live after the rate-limit/anti-bot block clears (one careful run).
* riteaid, overstock/bedbathandbeyond (same wall), biglots: may be closed or duplicates; check from saved data before counting.
* Localised prices from India on US luxury sites are other-market, not counted.
* CLAUDE.md "Latest run" figures predate today; update after the next full sequential run.

## What gets to 96%
769 now. The ~81 queue stores need ~47 to price in the owner's browser (likely 33-45 of the walled ones), then the cheap pins above (+3-6). Expected 94-96%. A paid unblocker or right-country exit would close the rest.
