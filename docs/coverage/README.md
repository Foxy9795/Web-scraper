# Raw coverage measurements (2026-10-02)

One JSON object per store: outcome class, discovery method and every page tried (URL, price, currency, layer, source, seconds).
Produced by `backend/scripts/measure_store_coverage.py --targets ../docs/TARGET_STORES.json`; classes are defined in that script's docstring and in FINDINGS.md section 13.

* `targets_baseline.jsonl`: the 500 target stores before the first-party API resolvers and the discovery fixes
* `targets_after.jsonl`: the same 500 after (headline in FINDINGS.md section 15: 180 -> 198 working, 0 wrong). Counts in the docs re-score both files with the final URL rules, so a raw summary differs by a few stores.
* `targets_browser_layer_js_shells.jsonl`: 19 JavaScript-shell stores re-run with the opt-in browser layer

Prices move and stores change; treat these as dated evidence, not a live status. Re-measure to refresh.
* `targets_amazon_storefronts.jsonl`: the 16 Amazon storefronts re-measured with the `ID_VERIFIED` class (FINDINGS.md section 16)
* `image_audit_96_pages.json`: 96 working pages, each image fetched and checked (FINDINGS.md section 16)

* `antigravity_candidate_pages.json`: **unverified candidates, not a measurement.** One product page per store that Antigravity's `omni_scraper` run
  (2026-10-14, its own `verified_850_report.json`) reported as priced, limited to stores that are not in `pinned_pages.json` (212 stores; 193 are in the
  850-store registry under the key used here, 19 are not registered yet and cannot be measured until they are added). Same shape as the pins file. Measure them
  with THIS tree's trust gate, using `--domains` so the candidates file is never rewritten:
  `python scripts/measure_store_coverage.py --pins ../docs/coverage/antigravity_candidate_pages.json --domains <comma-separated registry domains> --out <new>.jsonl --concurrency 4`.
  Until that is run and its output saved here, none of these stores may be counted as working.
* `registry850_run1.jsonl` (+ `.log`, `.log.err`): the full 850-store registry measurement of 2026-10-15, 512/850 (60.2%), 0 wrong. Pages used: `pinned_850.json`. FINDINGS.md section 25.
