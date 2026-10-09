# Raw coverage measurements (2026-10-02)

One JSON object per store: outcome class, discovery method and every page tried (URL, price, currency, layer, source, seconds).
Produced by `backend/scripts/measure_store_coverage.py --targets ../docs/TARGET_STORES.json`; classes are defined in that script's docstring and in FINDINGS.md section 13.

* `targets_baseline.jsonl`: the 500 target stores before the first-party API resolvers and the discovery fixes
* `targets_after.jsonl`: the same 500 after (headline in FINDINGS.md section 15: 180 -> 198 working, 0 wrong). Counts in the docs re-score both files with the final URL rules, so a raw summary differs by a few stores.
* `targets_browser_layer_js_shells.jsonl`: 19 JavaScript-shell stores re-run with the opt-in browser layer

Prices move and stores change; treat these as dated evidence, not a live status. Re-measure to refresh.
* `targets_amazon_storefronts.jsonl`: the 16 Amazon storefronts re-measured with the `ID_VERIFIED` class (FINDINGS.md section 16)
* `image_audit_96_pages.json`: 96 working pages, each image fetched and checked (FINDINGS.md section 16)
