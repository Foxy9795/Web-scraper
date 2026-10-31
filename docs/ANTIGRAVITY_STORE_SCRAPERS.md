# Store scrapers for the 2000-store list: base and hand-over for Antigravity

Written 2026-10-29. Audience: Antigravity (and anyone who adds a store). Read `CLAUDE.md` and `AGENTS.md` first; this file only adds what is specific to the store list.

## What exists

* **The list.** `docs/STORE_LIST_2000.csv` (name, domain, country, vertical, kind, confidence, platform guess, source) is the registry as it stands: the first 850 stores plus the researched additions in
  `backend/app/services/extra_stores.json` (merged into `store_registry.CANONICAL_STORES` at import). Target mix: 750 India, 500 US, 750 from the rest of the world, no overlaps.
  Candidates were researched from public ranking pages and checked for DNS only; **no store was requested**. Many additions are `confidence: low/medium`: a store that turns out to be dead,
  not a shop, or the wrong domain is removed from `extra_stores.json` (and the CSV is regenerated with `python scripts/export_store_list.py`).
* **The pipeline** every store goes through (do not bypass it): `ScraperCascade` (L0A first-party APIs -> L1/L2 HTTP -> L2B platform JSON -> L4 headless browsers), the **trust gate**
  (`scraper/trust.py`), page-type proof (`page_type.py`), the price/stock rules in `CLAUDE.md`. A store that the shared pipeline reads needs **no code**.
* **Per-store parsers** for stores it cannot read: one module per store in `backend/app/scraper/stores/extra/`, registered automatically. Create all three pieces at once:

      cd backend
      python scripts/new_store_scaffold.py example.in "Example India" --currency INR

  This writes the parser module (selector-table style), `tests/store_fixtures/<domain>/README.md` and `tests/stores/test_<slug>.py`. Platform families (a Shopify theme, a Magento
  theme, a WooCommerce plugin) get ONE module with several `DOMAINS`, not one file per shop.
* **Other levers** a store may need, in order of preference: a first-party JSON endpoint (`scraper/official_api_resolvers.py`, `platform_apis.py`), embedded page state
  (`scraper/embedded_by_id.py`), the selector table (`stores/selector_table.py`), the owner's own browser (extension) for walled stores. Never a stealth or evasion trick that
  the repository does not already document.

## Rules (from the owner; they have repeated them)

1. **Headless browsers only.** Never windowed, not even off-screen.
2. **No live trial-and-error against stores.** Reason from SAVED pages (`backend/data_app/extension_pages`, `backend/data_app/products/*/stores/*/pages`, the coverage runs' `*.html/` folders), write the
   parser and its test offline, then do ONE careful run. Repeated probing already got the owner's address blocked. A request log is kept for any live run.
3. **No invented values.** A price, currency, stock state, title or rating that the page does not state stays `None`. `tests/test_no_fabricated_values.py` guards this.
4. **Expected values come from the page**, written by a person looking at the saved page, never copied from what the parser printed.
5. Pacing: at most 8 stores at once in any run, one request per store at a time, `measure_store_coverage.py` defaults are the floor, not the ceiling.
6. Quote numbers honestly: the strict number and the over-"stores that sell online" number, both (see `CLAUDE.md` coverage section).

## The work, store by store

1. Take a store from `docs/STORE_LIST_2000.csv` (start with `confidence: high`, then by country: IN, US, then the rest).
2. Find a saved page for it or have the owner's extension save one; if no page exists, the store is "unmeasured": leave it for the run.
3. If the shared pipeline already reads the saved page (`python scripts/probe_saved_page.py <file>` prints title / price / currency / stock), add the page and its `.expected.json` as a fixture only.
4. Otherwise scaffold the parser, fill the selectors from the saved page, add 2-3 fixtures (normal, on sale, out of stock), run `pytest tests/stores -q`.
5. Never loosen a gate to make one store pass; add a labelled pair/fixture for any mismatch you find.

## Running the whole list

`python scripts/measure_store_coverage.py --targets ../docs/store_research/targets_2000.json --out coverage_2000.jsonl` (resumable). **Expect well over 24 hours** for 2000 stores at the default
pacing (the 850-store sequential run took about 17 hours; the list is 2.35 times longer and many new stores are slower, smaller sites). Run it as a scheduled task so it survives a session
reset (`schtasks`, see `CLAUDE.md` Windows gotchas), do not run pytest or a dev server at the same time, and move old `*.jsonl` outputs away first.

## Acceptance (what the final critic checks)

* `pytest tests/` green (known unrelated failures listed in `CLAUDE.md`), `ruff check .` clean, `node --test extension/tests` green.
* Every parser in `stores/extra/` has fixtures and a passing test; no parser returns a value the page does not state.
* The list is consistent: 2000 domains, no duplicates, the 750/500/750 mix, every domain resolves.
* Coverage numbers come from a real run, with the failure causes listed (wall / no price / no product page / dead).
