# Post-crawl report 2026-11-01

Source: `coverage_2000.jsonl` (1882 stores).

## Coverage

- clean (owner's 'working' definition): **1244 / 1882 = 66.1%**
- priced incl. single-source DOM_ONLY: **1466 / 1882 = 77.9%**
- outcomes: STRUCTURED_OK 489, ID_VERIFIED 439, NO_PRICE 224, DOM_ONLY 222, VERIFIED_FEED 198, BLOCKED 101, DOM_CORROBORATED 84, NO_PRODUCT_FOUND 52, UNREACHABLE 39, OUT_OF_STOCK 34

## Stores that failed only on network errors: 0

(`docs/coverage/retry_network_errors.txt`; no store was contacted to find them)

Not retried yet. Run: `python scripts/post_crawl_report.py --retry` (one careful, headless, concurrency-1 pass over exactly these stores).

## Offline accuracy on a random sample of saved pages (network blocked)

- pages sampled 400, priced None
- stock known 0.0% (inferred from a clean price: 0.0%)
- price spelled out in the page's own text: 0.0% (weak check)
- in-stock answers whose raw page text also has out-of-stock words (upper bound): 0.0%

