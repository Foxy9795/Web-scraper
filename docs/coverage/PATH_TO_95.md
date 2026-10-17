# Path to 95%: what is reachable and what is not (2026-10-16)

Source: last careful run (2026-10-14, all 850 stores, headless): `docs/coverage/overnight_summary.md`; classification below re-derived offline from the pages that run saved
(`backend/runs_2026-10-14/*.html/`). No store was contacted to produce this file.

## The arithmetic
* 850 stores; 33 are closed / merged / no online shop (`store_status_from_advisors.json`) -> hard ceiling 817/850 = 96.1% even if every online store worked.
* Clean now: 671 (78.9%). 95% of 850 = 808 stores -> needs +137.
* Not clean and online: 66 walled + 57 "real page, no price" + 17 "no product page" + 3 unreachable + 3 other = 146.
* Fixing EVERY non-walled gap (80 stores, an upper bound) gives 751 = 88.4%. The remaining ~7 points are the 66 walled stores: they need the owner's own browser
  (`walled_store_queue.html` + extension) or a non-Indian exit address. Neither is something the scraper can do from this machine without defeating bot detection.

## The 57 "real page read, no price", classified from the saved pages (current extractor re-run offline: 0 of 57 yield a price)
| Class | n | Stores | Verdict |
|---|---|---|---|
| Price only drawn by JavaScript / signed API (no price text in the HTML) | 25 | alza.cz bestbuy.com bstn.com casioindiashop.com cos.com dmm.com drmartens.com drop.com hoeffner.de mediaexpert.pl newegg.com notebooksbilliger.de oliveyoung.co.kr overstock.com porticoindia.com shopee.* (5) sofmap.com udaan.com ugreen.com vivo.com/in wingslifestyle.in | needs a browser capture or the store's own API; not fixable offline |
| Visible price text, but the PINNED page is a category / junk / other-market / maintenance page | ~17 of 23 | ae.com/aerie, asics.com/in, bedbathandbeyond, cambridgeaudio, footasylum, gmarket, jdsports.co.uk, jumia, lazada.* (2), microsoft.com (ar-xm), pichau (maintenance page), roots.com, showroomprive, tmall, world.taobao | wrong pins: re-pin a real product page (one verified request each, after the run) |
| Genuine product page, price only inside product cards (not the item's own) | 1 | brooksbrothers.com | browser needed |
| Genuine product page, price in plain markup, extractor misses it | 1 | ouraring.com (`data-cy="product-detail-price"` -> $59) | real extractor gap: candidate fix, needs a test and a measurement |
| Price declared as 0 / configure-to-order | 1 | dell.com/en-in (`"price":"0"`, no price text) | correct to reject |
| Pinned page is a category ItemList that lists real product URLs | 1 | purplle.com | re-pin one of the listed products |
| Challenge pages | 4 | coolblue.be digitec.ch galaxus.ch galaxus.de | walled |
| Product JSON-LD without offers (price drawn client-side) | 3 | canadiantire.ca hifiman.com rode.com | browser / API capture |

## Queue for the next session (in order; do none of it while a coverage run is active)
1. Oura `data-cy` price: add a test from the saved page, fix, run `pytest`, then re-measure only that store.
2. Re-pin ~17 wrong-pin stores and purplle (one request per candidate, per the owner's "no live trial and error" rule: batch them, one run).
3. 17 "no product page found": `archive_candidates.json`, advisor pins, address-shape picking.
4. Walled stores: owner's own Chrome pass or a different exit address. Decision belongs to the owner.

## Owner's two points (2026-10-16) and what the saved evidence says
* "The 66 walled are wrong": of 60 walled rows checked offline, 18 have a saved page that is clearly a challenge page; 42 have NO saved page (the label comes from the
  cascade's failure code at run time: WAF_CHALLENGE_BLOCKED / CAPTCHA_TRIGGERED); monoprice.com has a 448 KB page of real content that was flagged CAPTCHA_TRIGGERED
  (possible false wall). The fresh full run's phase 3 re-measures exactly these stores; its result decides how many are truly walled.
* "Replace the closed stores with ones that exist": plan in `swap_plan_2026-10-16.json` (36 closed/no-shop/redirect registry entries by the advisors' classes, the
  last run counted 33; 670 candidate domains from Antigravity's pools that are not in the registry). Apply ONLY after the current run finishes (the runner re-imports
  the registry per chunk), verify each new store with one request, and report two numbers: the new 850-list AND the original 817 online stores. Stores that are real but
  hard to read are NOT swapped out: that would measure the list, not the scraper.
