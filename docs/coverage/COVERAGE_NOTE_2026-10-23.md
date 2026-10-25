# Coverage note, 2026-10-23

## The number you can reproduce today
`python scripts/owner_browser_queue.py export` (reads `overnight_phase1-3.jsonl` in `backend/` plus `docs/coverage/triage/*.jsonl`) prints:

* **server-side clean: 670 / 850 = 78.8%**, which includes 23 out-of-stock items on genuine product pages. 8 out-of-stock readings on pages that are not products are NOT counted.
* owner-browser (last 7 days): +8, combined 678 / 850 = 79.8%.

**The 769 / 850 (90.5%) in `SCRAPER_REPORT_2026-10-19.md` cannot be reproduced from the files now in the tree.** It was computed when the root phase files held that day's merged
run; those files have since been replaced by a later, partial run (`analyze_overnight.py` shows 195 stores "not measured yet" because phase 3 is missing). Treat 769 as
"claimed on 2026-10-19, not re-verified". A fresh full measured run is the only way to get a trustworthy new headline.

## Out-of-stock false positives (fixed in the counting rule)
Eight stores counted as working because a page said "out of stock" were not product pages: moosejaw ("site is currently unavailable"), nectarsleep and woot (promo pages),
boots, paiinternational and shopbop (category pages), dmart and us-store.msi.com (generic titles). `coverage_queue.oos_page_is_a_product` now requires the page title to
match the product in the address and not be a promo / category / error page; `measure_store_coverage.scrape_one` uses the same test, so a landing page (bedbathandbeyond
"the-window-shop") is no longer labelled OUT_OF_STOCK in the first place. Tests: `tests/test_oos_listed.py`.

## Other changes
* `cascade_helpers.canonical_points_elsewhere` + `ScraperCascade.extract_from_rendered_html`: a page whose canonical address is another site's page with no shared product
  slug is "REDIRECTED_AWAY", not a reading of the requested product (barkbox.com -> bark.co campaign page; vitaminshoppe -> a brand's own shop). Sister-site same slug
  (jbl.com -> harmanaudio.com/1046.html) is kept. Tests: `tests/test_redirected_away.py`.
* `measure_store_coverage.non_product_url_reason` also rejects store-locator and vendor-form hosts (`local.`, `locator.`, `coop-ext.`), order/account paths (`/pedido/`,
  `/subpedido/`, `/orders/`, `/vendorCoopform/`), test items ("lswtest", "do-not-buy") and Overstock-style brand result lists. Tests: `tests/test_junk_pins.py`.

## Targeted live run of the 19 non-walled failing stores (started by the owner, full cascade as configured): finished
2 of 19 recovered: bjs.com (STRUCTURED_OK, L4_SELENIUMBASE, $59.99 / $299.99) and sierra.com (DOM_CORROBORATED, L4_SELENIUM_DRIVERLESS, $99.99). Both needed an anti-detect browser
tool, so quote them separately from "ordinary methods". The other 17: bedbathandbeyond (landing page, not counted), biglots / overstock (junk pins), pbteen, ralphlauren,
chewy, sallybeauty, ssg, coupang, lazada.com.my / .ph (NO_PRICE); cos, worten.es (NO_PRODUCT_FOUND); rh, mall.cz, magazineluiza, jumia (BLOCKED).
Rows: `backend/coverage_targeted_2026-10-23.jsonl`, copied to `docs/coverage/triage/targeted_2026-10-23.jsonl`.

**After merging: `owner_browser_queue.py export` prints server-side clean 672 / 850 = 79.1% (combined with owner-browser readings 680 / 850 = 80.0%).**

## Not done
* Disk pins (`triage/disk_pins_2026-10-23.json`): the offline search found no new pins for the non-walled failing stores; their real product pages need live discovery.
* The 49 walled stores: owner-browser route only.
