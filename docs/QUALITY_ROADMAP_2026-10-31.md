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

## 7. Claude's own opinion of the project and how to improve it (2026-10-31)

This is the assistant's judgment after the whole session, not a critic's score and not a measurement.

**Summary:** a serious, unusually honest piece of engineering that has outgrown its evidence. The code is ahead of the proof that it works.

**Strong**
* The trust model: unknown stays unknown, gates against wrong prices, enforced by tests. That is the right core for a price tool and rarer than any feature.
* The test suite (2,238 tests) and, since 2026-10-31, a CI run that passes on a clean Linux machine.
* Using the owner's own browser (the extension) as ground truth for stores that block servers: the best accuracy lever available.

**Worrying**
* Breadth over proof: 2,000 stores registered, 23 products tracked, no price hand-checked by a person. The critic scores of 4 to 5 reflect missing evidence, not missing code.
* The critic scores are partly circular (LLM opinions based on documents). Chase visible correctness (a wrong price on screen, a missed alert), not the number.
* Several agents editing one folder lost work to overwrites; the repository also carries duplicate code trees (root `app/` beside `backend/app/`), backup folders and run data.
* Defaults riskier than the owner's choices: development mode serves an anonymous local admin, any `Host` header is accepted, and the third-party reader is on although the documentation says it is opt-in.
* A lot of effort went into animation polish, the least valuable place to spend the next hours.

**What to do, in order**
1. Hand-check 200 prices (the sheet `docs/coverage/handcheck_2026-10-30.csv` is ready; about 3 to 4 hours). The single most valuable action. Fix what it finds, then repeat for stock.
2. Shrink the target to the tracked products: measure and report accuracy for the stores the 23 products live in, and show a per-store status (clear, walled, stale) on the dashboard.
3. Lock the defaults: `Host` check, launcher with a login, third-party reader off unless wanted (about a day of code; items 1, 2, 3 in section 4).
4. Clean the repository (remove the duplicate trees) and have every agent work on a branch that must pass CI before merging.
5. Decide what happens to alerts when the window closes: run as a background service, or state clearly that alerts pause (item 12 of the first critic, item 22 here).
6. Prune the registry to stores that work and quote coverage per confidence tier.

**Stop doing:** more critic rounds before step 1 is done, and new animation work.

**Risk note:** stores do react to scraping (hoka.com banned the owner's address). Staying gentle on the owner's address and leaning on the owner's own browser is the right instinct.

## 8. Status of the 31 requirements after the work of 2026-11-01

"Done" means done in code and checked by a test or a measurement (file named); it does not mean the rating moved by the amount in section 4: that needs a critic round.

| # | Requirement | Status |
|---|---|---|
| 1 | Host-header guard | **Done**: `TrustedHostMiddleware`, `tests/test_cors_origins.py` (foreign Host gets 400 on every route tested) |
| 2 | Launcher in production mode with login | **Not done, decision needed**: the guest admin still serves loopback requests; the Host guard and CORS close the browser route to it |
| 3 | Third-party reader off by default | **Done**: `ALLOW_THIRD_PARTY_READERS=False` (coverage will be lower on walled stores; re-measure) |
| 4 | Auto-click off / legal review | **Not done**: owner decision of 2026-10-30 (on); no legal review exists |
| 5 | Encrypt browser profiles | **Not done**: the profiles are live Chromium folders; encrypting them at rest needs a different design (do not keep them, or keep them on an encrypted volume) |
| 6 | `pip-audit` / `npm audit` clean | **Done**: lock file audited (64 advisories fixed on 2026-10-31), `npm audit --omit=dev`: 0 |
| 7 | Independent penetration test | Needs money |
| 8 | No secrets in logs | **Done**: webhook URLs logged as host only; `tests/test_log_hygiene.py` |
| 9 | Human hand-check of 300 prices | Owner (the 200-row sheet is still empty) |
| 10 | Feed mismatch counted as wrong | **Done**: `measure_store_coverage.classify`, `tests/test_coverage_harness.py` |
| 11 | Nightly second reader | Not done (API cost) |
| 12 | Stock: at most 3% wrong out-of-stock | **Partly**: 0 wrong where the store does not state out of stock; 5 disputed by the store's own structured data (needs a human); wrong in-stock 1 of 38 (2.6%) |
| 13 | Regression input frozen | **Done**: `docs/coverage/stock_regression_domains.json`, two runs identical |
| 14 | Amazon stock known after one owner pass | Needs the owner's browser pass |
| 15 | Human stock check of 100 pages | Owner |
| 16 | Coverage on the defined denominator | **Measured, bar not met**: 1,882 of 2,000 stores in the file; clean 66.1%, 77.9% with single-source; no "findable product page" denominator yet |
| 17 | Reproducibility rerun of 100 stores | Not done (contacts stores) |
| 18 | Walled-store clear rate | Owner (own browser) |
| 19 | Clean-VM install | Owner (a VM) |
| 20 | Signed installer | Needs money |
| 21 | Uninstall test | Owner |
| 22 | Alert delivery proof (30 days) | Needs time; the log exists (`data/alert_log`) |
| 23 | Exact restore drill | **Done**: counts recorded at backup time, `tests/test_db_backup.py` |
| 24 | Unattended uptime | Needs time; no start-at-boot (Windows refused a scheduled task earlier) |
| 25 | Off-machine backup | Owner decision |
| 26 | 100k-row performance | **Done**: `scripts/measure_scale.py`: list p95 36 ms, product page p95 847 ms on 100,214 readings (the first run, 727 ms on 74,077 readings, was corrected in section 9) |
| 27 | 390 px and 1440 px checks | **Done**: `scripts/measure_ui_quality.py` (see `docs/coverage/ui_quality_2026-11-01.json`) |
| 28 | Accessibility audit | **Done for 6 pages**: axe-core, 0 critical / 0 serious after fixes; moderate findings (landmarks, heading order) remain |
| 29 | README numbers checked | **Done**: `tests/test_docs_numbers.py` |
| 30 | Export and erase personal data | **Done**: `/api/v1/personal-data/export|erase`, Settings -> Developer, `tests/test_personal_data.py` |
| 31 | Migration test on a copy | **Done**: `scripts/check_migration_on_copy.py`, 25 tables, 2,898 rows kept |

Also from the critic's weakest list: the Codex folder's useful changes were merged (see `CLAUDE.md`, Round 20); one honest warning stays: 22.9% of the in-stock answers on 400 saved crawl pages also contain out-of-stock words somewhere in the raw text (hidden templates explain many, not proven all).

## 9. Critic round 3 (2026-11-01, after the work in section 8) and the corrections

Overall **4.9/10** (round 2: 4.6). Install and launch 5.0, daily usability 5.5, accuracy evidence 4.2, coverage 3.5, stock 5.3, reliability and operations 6.3, trust and privacy 4.5, UI quality 6.0.
The critic verified: 212 targeted tests, byte-identical regression runs, the Host guard, the classifier band, the restore sidecar, the id tie-breaker, the session-storage cache fix.

**Overclaims it found in the first version of section 8 and the Round 20 notes (all corrected in the same commit series):**

| Claim | What is true |
|---|---|
| Coverage clean 66.1%, 77.9% | Those figures count 34 pages with no price. Priced and clean: **1,210 / 1,882 = 64.3%**; priced incl. single-source: **1,432 / 1,882 = 76.1%** |
| "Finished 2,000-store crawl" | The crawl ended with **1,882 of 2,000** stores in its file |
| 100,000+ readings | First run 74,077; second run **100,214**: list p95 36 ms, product page p95 847 ms |
| "0 wrong out-of-stock" | 0 only where the store's own data does not say out of stock; headline **5 of 41 = 12.2%** (bar 3%), all 5 disputed by the store's own schema.org data and not proven wrong |
| WRONG rule closes the INR hole | The first band (75 to 130) still accepted a 100x paisa error; now only the live USD rate (+/- 6%) is exempt |
| Offline accuracy section of the report | Was stale (read a broken run); regenerated |
| Migration check | Revision `0014_user_interests` before and after: the copy was already current; it proves no row loss, not that a migration ran (the migration tests cover that) |
| Erase | Deletes database rows of the user (now scoped); backups and on-disk stores are not erased and the answer says so |
| CI passes on Linux | Seen by the owner for the backend job on 2026-10-31; no run link for the final commits |

**Remaining for 9.8 (critic):** launcher production mode with login (2 to 3 days), nightly second reader, 10-page axe run plus keyboard checks, reclassify the crawl file, then the owner's items (hand-check 300 prices, 100 stock pages, clean-VM install and uninstall, 30 days of alert receipts, 14 days of uptime, pen test, signed installer). Estimate: code-only about 5.8 to 6.2; with the owner's items about 7.0 to 7.5; 9.8 needs independent reproduction across many stores, an external audit and months of unattended logs.

### 9b. Final UI audit (10 pages, both widths) and what is still open

`scripts/measure_ui_quality.py` with axe-core on `/`, `/new-arrivals`, `/search`, `/compare`, `/settings`, `/products/1`, `/groups`, `/stores`, `/login`, `/register` at 390 px and 1440 px: **18 of 20 entries pass**; 0 critical and 0 serious accessibility violations; no sideways scroll; worst LCP 2.19 s. The wider run found and fixed a critical unlabeled select on `/register`, a layout shift on `/groups` (0.19) and the wrong skeleton size on `/stores`. **Still failing: `/stores` CLS 0.38 to 0.45, only when opened after other pages in one browser session** (cards first paint at the top, then jump 372 px when the header block arrives); alone it is 0.003 to 0.005. Requirement 27 is therefore **met for 9 of the 10 pages**, not all 10.

## 10. Critic round 4 (2026-11-01, HEAD 43b03d7) and what was done after it

Overall **5.2/10** (round 3: 4.9). Install and launch 5.5, daily usability 5.7, accuracy evidence 4.8, coverage 3.8, stock 5.3, reliability and operations 6.5, trust and privacy 5.0, UI quality 6.0.
The critic reproduced the 67.4% reader-free figure and the stock regression, and named these overclaims (all corrected in README / CLAUDE.md): the clean install was a fresh clone on the same machine and predates three commits; 67.4% is a subtraction, not a re-measure; the second reader price check covered 77 of 108 pages with a 95% lower bound of 82.4%; "window opens at about 2 s" had no measurement file (now `backend/logs/startup_timing.jsonl`); the GPU matcher commit rewrote the whole file's line endings; seven parser changes were not in the round description.

**Code-fixable items it listed and their state:** regenerated crawl report and a test that ties README to the crawl file (done); parser regression on the frozen pages (done: three pages moved, all toward "unknown"); stock bars (wrong in-stock 2.7%, wrong out-of-stock 3.0% after the conflict state; unknown 24.7%); clean tree (raw run outputs ignored, eight broken vendored gitlinks untracked); startup measurement (done); re-run of the clean-install test on current HEAD (pending); launcher production mode with login (NOT done: it changes how the owner opens the app, so it waits for the owner's decision); nightly second reader (not done: API cost); 10-page axe plus keyboard checks and the read-pairs panel audit (not done); erase covering backups and file stores (not done).

**Owner-only (unchanged):** 300-price and 100-stock human hand-checks, clean-VM install and uninstall, reader-off re-measure of the 164 reader-only stores and the 118 unmeasured stores, 30 days of alert receipts and read-pair data, 14 days of uptime, penetration test, signed installer, decisions on CAPTCHA auto-click default, profile encryption and an off-machine backup.

Critic's estimate: code-only items about 2 weeks, 5.8 to 6.2; with the owner's items 7.0 to 7.5; 9.8 needs independent accuracy replication across many stores, an external audit and months of unattended logs.


## 11. Second Opus review and critic round 5 (2026-11-01, night)

**Critic round 5: 5.3/10** (round 4: 5.2). Install and launch 5.5, daily usability 5.4, accuracy evidence 4.8, coverage 3.8, stock 5.3, reliability and operations 6.4, trust and privacy 5.1, UI quality 6.0 (not re-measured).
The critic ran 70 targeted tests (all pass), 2,275 of the full backend suite (all pass), reproduced the stock regression (wrong out-of-stock 1/33, wrong in-stock 1/37, 23 unknown) and the reader-free coverage figure (1,268 of 1,882 = 67.4%), and found four new or still-open alert failures plus stale text.

**Fixed after it (Round 21b in CLAUDE.md has the detail):** alert step in a savepoint (a failing alert never erases a reading); held browser readings change nothing and can be confirmed by later readings; target alerts re-arm after a re-cross; scheduler and extension share one alert lock; non-product-section and filter rules no longer beat a product id; carousel buy buttons are not a stock conflict; hyphenated domain tokens do not brand products; `npm start` binds loopback; installer unblocks only its own scripts; README and roadmap text corrected (round numbers, test count, the stock claim, the CAPTCHA wording, the 847 ms benchmark); a committed stock regression record after the conflict rule (`stock_regression_2026-11-01_after_conflict.json`: wrong out-of-stock 1/34 = 2.9%, wrong in-stock 1/37 = 2.7%, 22 unknown).

**Still open, code (small):** stock inference is not labelled in the UI; the extension ingest does not take the per-product scheduler lock (it takes the shared alert lock); the `/stores` layout shift; the audit of the 10 pages with keyboard-only use.
**Still open, owner-only:** unchanged from section 10 (login / production mode, 300-price and 100-stock human hand-check, clean-VM install, signed installer, pen test, 30 days of alert receipts, 14 days of uptime, CAPTCHA default and legal review, profile encryption, off-machine backup, the wrong listings 57 / 34 / 77).
**Accuracy honesty:** the second reader's strict price agreement is 70 of 87 = 80.5% (95% range 70.9 to 87.4); 90.9% counted only rows where both sides had a price. A reader that is an LLM on a text digest is not a person on the live page.
