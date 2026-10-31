# PriceHound: quality ratings and the road to 9.8/10 (2026-10-31)

This document records what independent critics (cheap LLM agents with web research, no stake in the code) said about PriceHound on 2026-10-31, what was fixed because of it, and exactly what is still
required to reach 9.8/10. Critics are LLMs, not people: their scores are structured opinions grounded in the files and in cited public pages, not measurements. Competitor scores come mostly from
third-party snippets, not from using those products. Nothing below is a measured user-study result.

## 1. Rating history

| Critic | Setup | Overall | Notes |
|---|---|---|---|
| Benchmark critic, round 1 (earlier) | 15 products, web research | 5.5 (use case 6.0) | Five earlier rounds ended at 5.0 to 5.5 |
| Finished-product comparison (resumed critic) | ~30 products | 5.0 (product-readiness 4.0) | Ranked about 15th to 17th of ~30 |
| Fresh critic, no context | 11 products | 5.3 | Last of 11; install scored 3 |
| Fresh critic, cheap, files only | read-only | 4.5 | Asked for 9.5 checklist |
| High-effort critic, round 1 | research + offline checks | 4.0 | Found CORS hole (trust 1.5) |
| High-effort critic, round 2 (after CORS fix) | same, with context | **4.6** | Trust 3.0 |

Round 2 per-area ratings: install and launch 4.5, daily usability 5.5, accuracy evidence 4.0, coverage 3.5, stock 5.0, reliability and operations 6.0, trust and privacy 3.0, UI quality 5.0.

Competitor reference (critic's judgment, sources in its reports): Google Shopping 7.5 to 7.7, Keepa 7.3 to 8.0, Idealo / PriceRunner 6.9 to 7.0, CamelCamelCamel 6.6 to 7.0, PriceBuddy 6.0 to 6.5,
Prisync 6.4 to 6.5, changedetection.io 6.0 to 6.3, Visualping 5.7 to 6.0, Honey 5.5 to 5.8.

## 2. Fixed on 2026-10-31 (all on `master`, full backend suite green: 2,171 non-browser + 67 browser tests)

* **CORS** (security): any website could read and write the local API. Only the dashboard's own addresses are allowed now (`backend/app/main.py`, `tests/test_cors_origins.py`).
* **Stock**: a silent server read no longer erases a known out-of-stock; a server-read Amazon out-of-stock shows as unknown until the owner's browser read it; embedded-state and meta prices never
  imply stock (`product_ingestion.py`, `stock_inference.py`).
* **Wrong prices**: embedded-state prices must be spelled out in the visible page (a recent extractor read AUD cents 300900 on a Peloton page) (`cascade._extract_next_data_product`).
* **Pop-ups** stuck low on the page (page wrapper kept `will-change`); picture choice rejects banners, back-of-box cards and sliver side views; glued cents ("16 98 EUR") not read as 1698.
* **Product**: one-click launcher (`PriceHound.bat`, shortcuts with no console window, `Uninstall.bat`), servers run hidden, stop-when-closed and open-mode settings, Settings -> Developer with
  diagnostics and "Store all scraped data" (off by default).
* **Install**: the installer uses the frozen `requirements.lock.txt`; `amazoncaptcha` moved to `requirements-optional.txt`.

## 3. Still open (verified by the critic or by us)

* Foreign `Host` headers are accepted (DNS rebinding possible); development mode serves a guest admin on every launcher start.
* `ALLOW_THIRD_PARTY_READERS` defaults to **True** in `backend/app/core/config.py` although its comment says opt-in: product URLs are sent to `r.jina.ai` when a store blocks us (about 8% of crawl pages).
* CAPTCHA solving and extension auto-click are on by default (owner's decision, 2026-10-30); no written legal / terms-of-service review exists.
* Browser profiles are stored unencrypted.
* `scripts/measure_store_coverage.py` skips the "wrong" verdict for INR prices on non-.in domains (gynoveda.com: ours 20,634.8 vs feed 499.0 counted as working).
* Stock accuracy last measured at 6 of 42 wrong out-of-stock (14.3%) and 1 of 39 wrong in-stock, before the overwrite fix; the stock check reads a file the running crawl keeps writing, so two runs differ.
* The restore drill compares against the live database, so it shows row drift (products 24 vs 23).
* Not done: human hand-check of prices (0 of 200 filled), live stock check, walled-store clear rate, clean-machine install, signed installer, 30 days of alert logs.
* Coverage on the partial 2,000-store crawl (1,650 rows): 67.9% clean, 79.8% counting single-source readings; no final report yet (`scripts/post_crawl_report.py --retry` after the crawl).

## 4. Requirements for 9.8/10 or higher (critic's list, with effort and expected effect)

"Code" = code can fix; "Owner" = needs the owner's time, a decision or money.

### Security
1. Allow only `127.0.0.1:8010` and `localhost:8010` as `Host` (TrustedHostMiddleware); test that a foreign Host gets 400 on every route. Code, 2 h, trust +0.5.
2. Launcher runs with `PRICEHOUND_ENV=production` plus first-run registration and login; an unauthenticated request to a personal endpoint returns 401. Code, 2 to 3 days, trust +1.0.
3. `ALLOW_THIRD_PARTY_READERS` default False; a fresh 100-store run yields 0 reader rows. Owner decision, 5 min (coverage will fall; re-measure), trust +0.5.
4. Auto-click default off with per-site disclosure and a written legal review of the solvers. Owner decision + 1 day, trust +0.5.
5. Encrypt browser profiles with the vault key; search the data folder for cookie text: 0 hits. Code, 1 day, trust +0.3.
6. `pip-audit` on the lock file and `npm audit --omit=dev`: 0 high or critical. Code, 2 h, trust +0.2.
7. Independent penetration test of the local API and extension: 0 open high or critical. Owner (money), 3 to 5 days, trust +0.7.
8. Backend logs contain no tokens or addresses (grep plus test). Code, 2 h, trust +0.2.

### Accuracy proof
9. Human hand-check of 300 live prices, stratified by country and layer, recorded in `docs/coverage/handcheck_*.csv`: agreement at least 97%, Wilson 95% lower bound at least 93%, no stratum below 90%.
   Owner, 6 to 8 h, accuracy +2.0.
10. Any feed mismatch is "wrong" unless a currency conversion is provably known (gynoveda becomes wrong). Code, 2 h, accuracy +0.3.
11. Nightly second-reader sample of 50 live pages with mismatches queued; at least 95% agreement over 30 nights. Owner (API cost) + 1 day of code, accuracy +0.5.

### Stock
12. Frozen 93-page regression: wrong out-of-stock at most 3% and wrong in-stock at most 2% (now 14.3% and 2.6%). Code, 1 to 2 days, stock +1.0.
13. The regression snapshots its input; two consecutive runs identical. Code, 1 h, stock +0.2.
14. At least 80% of Amazon listings have a known stock status after one pass in the owner's browser. Code + about 1 h of the owner's time, stock +0.5.
15. Human live check of 100 stock readings, at least 97% correct. Owner, 2 to 3 h, stock +0.5.

### Coverage
16. Define the denominator as the registry stores with at least one findable product page; at least 85% clean of that denominator, with not-found and blocked stores reported separately.
    Code (report) + 2 to 3 days of machine time, coverage +2.0.
17. Re-run 100 random stores twice; the same outcome class at least 90% of the time. Code, 1 day, coverage +0.5.
18. Measure how many walled stores clear in the owner's own browser. Owner, 1 day, coverage +0.5.

### Install
19. Clean Windows 11 VM, empty folder, zero manual edits, `/health` 200 within 120 s, log archived. Owner (VM), 1 day, install +1.5.
20. Authenticode-signed installer. Owner (money, certificate lead time), install +0.5.
21. Uninstall test: no PriceHound processes, shortcuts removed, data kept. Owner, 2 h, install +0.3.

### Reliability and operations
22. Every alert stored with a channel receipt; at least 99% delivered within 15 minutes over 30 days, 0 missed. Code 1 to 2 days + 30 days of waiting, reliability +1.0.
23. Snapshot-consistent restore drill (SQLite `.backup`, then compare): zero row differences across all 25 tables, monthly, automated. Code, 1 day, reliability +0.5.
24. At least 99% `/health` success over 14 days with start-at-boot and a watchdog, no manual fixes. Code 1 day + 14 days, reliability +0.7.
25. A backup copy kept off this machine. Owner decision (maybe money), reliability +0.3.
26. Performance at 100k price rows (seeded temporary database): product list p95 at most 300 ms, chart page at most 1 s. Code, 2 to 3 days, reliability +0.3.

### UI, accessibility, documentation, data rights
27. Playwright checks at 390 px and 1440 px: no horizontal scroll, layout shift at most 0.1, LCP at most 2.5 s, screenshots reviewed. Code, 2 days, UI +1.0.
28. axe-core: 0 critical or serious issues on 10 main pages; keyboard reaches every action; contrast at least 4.5:1. Code, 2 days, UI +0.5.
29. README and CLAUDE.md numbers generated from the last run with a CI check. Code, 2 h.
30. Export and delete-all of personal data with a round-trip test. Code, 1 to 2 days, trust +0.3.
31. Migration test: `alembic upgrade head` on a copy of the owner's database, row counts match. Code, 1 day, reliability +0.2.

## 5. Plan and ceiling (critic's estimate)

* Code only, about 5 to 6 days (items 1, 2, 5, 6, 8, 10, 12, 13, 23, 27, 28, 29, 30, 31): about 5.8 to 6.0 overall. Item 2 (login) is the largest and may take more than a week.
* Owner time and money: the two hand-checks (9, 15) about +0.6; clean install and uninstall (19, 21) about +0.4; a finished coverage run and walled-store measurement (16, 18) about +0.5; 30 days of
  alert logs and 14 days of uptime (22, 24) about +0.3; pen test and signed installer (7, 20) need money.
* Realistic ceiling in three months: about 7.5 to 8.0. 9.8 would need independent reproduction of accuracy across many stores, an external audit and months of unattended logs; a single-owner tool
  is not expected to reach it without that evidence.

## 6. How to re-measure

* Tests: from `backend`, `python -m pytest tests -q -p no:cacheprovider -k "not browser and not playwright and not zendriver and not end_to_end"` (about 6 min) and the same with `-k "browser or
  playwright or zendriver or end_to_end"` (about 5 min), then `python -m ruff check .`, `python verify_rule1_deps.py` and, in `frontend`, `npx tsc --noEmit`.
* Stock: `python scripts/stock_regression.py` (offline, network blocked); price agreement: `scripts/make_labeler_input.py` then `scripts/score_labels.py`; hand-check: fill `docs/coverage/handcheck_*.csv`
  and run `scripts/handcheck_score.py`; coverage after the crawl: `python scripts/post_crawl_report.py --retry`.
* A critic round: resume the benchmark agent with the changes and ask for the same table; keep its limits (read-only, no store contact, temporary data directory for any probe).
