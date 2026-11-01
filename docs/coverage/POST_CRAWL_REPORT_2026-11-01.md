# Post-crawl report 2026-11-01

Source: `coverage_2000.jsonl` (1882 stores).

## Coverage

- WORKING (the owner's definition: the store's page was read properly; includes 34 pages that say unavailable and carry NO price): **1244 / 1882 = 66.1%**
- priced and clean (verified, corroborated or from the store's own feed; a real price, no out-of-stock pages): **1210 / 1882 = 64.3%**
- priced incl. single-source DOM_ONLY (a real price, no out-of-stock pages): **1432 / 1882 = 76.1%**
- priced incl. single-source, WITHOUT the 164 stores priced only through a third-party reader (the shipped default has it off): **1268 / 1882 = 67.4%**
- (working + single-source, the older headline: 1466 / 1882 = 77.9%)
- outcomes: STRUCTURED_OK 489, ID_VERIFIED 439, NO_PRICE 224, DOM_ONLY 222, VERIFIED_FEED 198, BLOCKED 101, DOM_CORROBORATED 84, NO_PRODUCT_FOUND 52, UNREACHABLE 39, OUT_OF_STOCK 34

## Stores that failed only on network errors: 0

(`docs/coverage/retry_network_errors.txt`; no store was contacted to find them)

Not retried yet. Run: `python scripts/post_crawl_report.py --retry` (one careful, headless, concurrency-1 pass over exactly these stores).

## Offline accuracy on a random sample of saved pages (network blocked)

- pages sampled 400, read without error 400, errors 0, priced 363
- stock known 90.9% (inferred from a clean price: 4.1%)
- price spelled out in the page's own text: 100.0% (weak check)
- in-stock answers whose raw page text also has out-of-stock words (upper bound): 22.9%

