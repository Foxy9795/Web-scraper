# Major 50 stores: coverage and verification

Generated from `docs/coverage/major50_run1.jsonl` (server measurement, 2026-10-15) and `docs/coverage/major50_browser_check.jsonl` (the same pages opened in a real Chromium, looking for the scraped price in the page text).

* **Server reads it** = the scraper returned a price or a stated out-of-stock. **Browser check** = CONFIRMED (page shows that exact price), NOT_SHOWN (loaded, price not in text: not confirmed), CHALLENGE (bot-check page: nothing concluded, nothing worked around), LOAD_FAILED.
* Stores the server cannot read are covered by the **browser extension** (the user's own browser); `tests/test_extension_manifest.py` fails if any of these 50 is missing from it.
* The independent check found **2 wrong results among the 38 priced pages** (Amazon.de, Amazon UK), both fixed. Earlier claims of "0 wrong" only meant none was visible to the harness's own checks.

| Store | Server reads it | Last price | Browser check | Notes |
|---|---|---|---|---|
| amazon.com | yes | 2699.0 USD | CONFIRMED |  |
| amazon.co.uk | yes | 19.87 GBP | NOT_SHOWN (checker false positive) | Currency was wrong before fix: Amazon showed USD 19.87 and the scraper labelled it GBP. Fixed: currency taken from the price text; with the GBP cookie the page shows 15.00 GBP. |
| amazon.ca | yes | 28.89 CAD | CONFIRMED |  |
| amazon.de | yes | 63.99 EUR | NOT_SHOWN | WRONG before fix: read a sponsored/other-seller price (59.98/63.99/199.00) for an item with no buy box (page: cannot be shipped to this location). Fixed: no price. Regression tests added. |
| amazon.co.jp | yes | 2980.0 JPY | CONFIRMED |  |
| amazon.in | yes | 529.0 INR | CONFIRMED |  |
| walmart.com | yes | 31.69 USD | CHALLENGE |  |
| target.com | yes | 34.99 USD | NOT_SHOWN | price is rendered by script; not visible in the browser text, so not independently confirmed |
| bestbuy.com | yes | 228.0 USD | LOAD_FAILED |  |
| ebay.com | yes | 24.99 USD | NOT_SHOWN | the pinned listing has ended (browser: Error Page); stored as out of stock |
| costco.com | yes | 1299.99 USD | NOT_SHOWN | price hidden until sign-in / location in the browser; server reads the page's structured data |
| homedepot.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| lowes.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| newegg.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| bhphotovideo.com | yes | 9824.0 USD | CHALLENGE |  |
| apple.com | yes | 3199.0 AED | CONFIRMED |  |
| nike.com | yes | 30.0 USD | CONFIRMED |  |
| adidas.com | yes | 160.0 USD | NOT_SHOWN | price not in browser text; not confirmed |
| wayfair.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| macys.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| kohls.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| nordstrom.com | yes | 148.99 USD | NOT_SHOWN | site served a queue/closed page to the browser; server result came from the rendered page |
| sephora.com | yes | 28.0 USD | CHALLENGE |  |
| ulta.com | yes | 72.0 USD | CONFIRMED |  |
| gamestop.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| dell.com | yes | 5549.18 EUR | CHALLENGE |  |
| hp.com | yes | 3899.0 MYR | CONFIRMED |  |
| lenovo.com | yes | 899.99 USD | CONFIRMED |  |
| samsung.com | yes | 2589.0 AED | CONFIRMED |  |
| sony.com | yes | 114.99 USD | CHALLENGE |  |
| microcenter.com | no (extension) | - | - | refuses server requests |
| staples.com | yes | 62.79 USD | CHALLENGE |  |
| zappos.com | yes | 59.99 USD | CONFIRMED |  |
| footlocker.com | yes | 50.0 USD | CONFIRMED |  |
| etsy.com | no (extension) | - | - | refuses server requests |
| argos.co.uk | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| currys.co.uk | yes | 549.0 GBP | CHALLENGE |  |
| johnlewis.com | yes | 95.0 GBP | LOAD_FAILED |  |
| zalando.de | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| flipkart.com | yes | 561.0 INR | CONFIRMED |  |
| myntra.com | yes | 909.0 INR | LOAD_FAILED |  |
| croma.com | yes | 13999.0 INR | CHALLENGE |  |
| reliancedigital.in | yes | 106540.0 INR | CONFIRMED |  |
| tatacliq.com | yes | 750.0 INR | NOT_SHOWN | page text empty in the browser; not confirmed |
| nykaa.com | yes | 1399.0 INR | LOAD_FAILED |  |
| ajio.com | yes | 1799.0 INR | CHALLENGE |  |
| vijaysales.com | yes | 11990.0 INR | CONFIRMED |  |
| snapdeal.com | yes | 354.0 INR | CONFIRMED |  |
| meesho.com | no (extension) | - | - | no price on the sampled page (wall, JavaScript-only page, or a stale sample) |
| decathlon.in | yes | 3499.0 INR | CONFIRMED |  |

**Server reads 38 of 50. Independently confirmed in a browser: 17 of those.** The rest of the 38 could not be confirmed this way (bot checks, load errors, or prices rendered by script) and are listed above, not counted as confirmed.
