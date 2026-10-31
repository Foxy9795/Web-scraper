# Standing Rules for AI Agents & Contributors (Non-Negotiable)

Any AI assistant or contributor modifying PriceHound must follow these rules.

---

## 1. 🛡️ Dependency Completeness Gate (Clean Venv Verification)
- Any import used anywhere in `backend/app/` must be listed in `backend/requirements.txt`.
- `python backend/verify_rule1_deps.py` enforces this (it derives paths from its own location — it checks the tree it lives in).
- Before claiming the suite passes, run it from a fresh virtualenv built from `requirements.txt`.

## 2. 🔒 Secrets Never Enter Deliverables
- `.env`, databases, `data/`, session vaults and browser profiles must never be committed, zipped, baked into a Docker image
  (`.dockerignore`) or pasted into reviews. CI fails if such files are tracked.
- `.env.example` contains placeholders only. If a secret was ever shipped in a bundle, rotate it.
- Never put credentials in URLs (query strings are logged); use headers.

## 3. 📊 Transparent Store Coverage (No Inflated Claims)
- Quote measured numbers (`README.md` → *Store coverage*): registered stores vs. dedicated parsers vs. selector overrides vs.
  generic extraction. "Registered" is not "verified". Never advertise "dedicated scrapers for all N stores".

## 4. 🧪 No Self-Certification & Reproducible Verification
- Never claim "all issues resolved" without raw, reproducible output (exact commands, exit codes, counts).
- A passing mock is not proof: tests that mock a function must use its real return contract
  (e.g. `ScraperCascade.scrape` returns `(data, layer)`), otherwise they hide the bug they should catch.

## 5. 🔌 Test Isolation & Fixture Consistency
- API tests use the `client` fixture from `tests/conftest.py`; never build ad-hoc `AsyncClient(ASGITransport(app))`.
- `conftest.py` points the database, data dir and secrets at a temp directory and clears third-party credentials.
  Tests must not write into the source tree, read a developer's real keys, or call external services.

## 6. 🚧 Security Invariants
- No endpoint that fetches a URL, calls a paid API, or changes shared configuration may be anonymous in production.
- Every server-side fetch of a user-influenced URL goes through the SSRF guard on **every hop**.
- Authentication fallbacks (guest sessions) must be gated by `settings.guest_access_enabled` and impossible in production.
- Data rendered into other origins (extension overlay) is escaped; LLM output is validated before it is returned.
- Automated CAPTCHA solving, bot evasion, and anti-fingerprinting stealth engines are fully allowed, authorized, and actively enabled across the codebase (owner's decision, Oct 2026). Zero-API local solving (audio speech-to-text, OpenCV puzzle slider matching, neural OCR denoising, minimum-jerk kinematics) is prioritized to bypass challenges without third-party API dependencies.
## 7. 🧱 Honest Data
- Prices, history and telemetry come from real scrapes only — never synthesize rows (no "backfill" scripts that invent attempts).
- Implausible readings are held/flagged and excluded from historical statistics (`services/price_sanity.py`).

## 8. 🚫 No Invented Values (enforced by a test)
- An unknown price, shipping cost, seller, condition, stock state, rating or title stays **unknown (`None`)**. Never fall back to a literal
  (`... else 4.99`, `price = parsed or 49.99`, `rating=4.5`) or to placeholder text ("Marketplace Merchant", "Tracked Product", "Standard Delivery (2-4 days)").
- `backend/tests/test_no_fabricated_values.py` scans `app/scraper`, `app/services` and `app/api` and fails on these patterns. Fix the code; only add to its `ALLOW`
  list for a policy constant or a blocklist, with a written reason.
- Scraper tooling (owner's decision, Oct 2026): browser-grade fetching for **public product pages** is in scope and is used on purpose: TLS impersonation (curl_cffi),
  stealth browsers (Camoufox, patchright, zendriver), the NopeCHA free tier, FlareSolverr, Botright and CAPTCHA solvers. Keep the boundary: never log in to a store, never get around a paywall or
  member-only content, never collect personal data, keep the per-domain pacing and circuit breaker, and keep every result behind the trust gate. A store that still blocks
  us is "blocked" in the coverage report; the fallbacks are the browser extension (the user's own browser) or an explicit, user-approved managed API.

## 9. 🤝 Handover to another AI (read this first if you are not the AI that wrote this tree)
- Start a **fresh session** and read, in order: `CLAUDE.md` (the traps), `FINDINGS.md` (what was measured and why), this file. Long chats degrade; this repo is the memory.
- `Claude/pricehound` is the single canonical tree. Do not copy files from other variant folders and do not "merge" their numbers; bring ideas, then re-implement with tests.
- A change is accepted only when all of these pass, with the raw output pasted into your report:
  1. `cd backend && pytest tests/` (no skips added to hide failures)
  2. `ruff check .` and `python verify_rule1_deps.py`
  3. `python scripts/run_probe.py` (live: non-product pages get no price, currency labels right, Shopify prices equal the store's own feed) — FAIL must be 0
  3b. for anything that touches image extraction: `python scripts/audit_images.py --coverage ../docs/coverage/targets_after.jsonl --limit 60` (every image must load)
  4. for anything that claims more stores work: `python scripts/measure_store_coverage.py --out coverage.jsonl` on the affected stores at concurrency <= 8, summarised with `--summarize`
- Report only measured numbers. Coverage is the count from the harness, never the number of registry rows. If a result could not be checked against an independent source
  (a store feed or a real browser), say so.
- Never write to, or run commands in, another AI's folder; never touch a database you did not create (work on a copy).

## 10. 🗂️ Permanent Data Archive (owner's requirement, Oct 2026 — do not break it)
- Everything scraped is stored on the laptop, forever, in labelled folders. Three trees under `DATA_DIR` (`backend/data` in dev):
  `products/<id>-<slug>/` (tracked products: `product.json`, specs, weight, images, `events.jsonl`, and `stores/<domain>/` with `listing.json`, append-only `price_history.jsonl`, `delivery.json`, `reviews.json`, last 3 raw pages);
  `store_archive/<domain>/` (every store: `store.json`, `readings.jsonl`, `products/<url-hash>/`) built from the coverage runs; `product_groups/<key>/` (the same product across stores, with `variant_conflicts` / `possible_matches`).
- The database and the run files stay the source of truth; archives are rebuilt idempotently (`tools/rebuild_archive.py`, `tools/archive_coverage_runs.py`). A second rebuild must change no file.
- History only grows: never delete readings, never rewrite a reading id (a changed id duplicates rows on the next import). Fix display problems at read time (`currency_display`, `title_status`), not in stored data.
- Never merge different variants (colour, capacity, size, model suffix) silently: a conflicting member goes to `variant_conflicts` with the reason.
- Back up before any repair of generated data (zip in `backend/data/backups/`). Archive writes happen through queued, guarded hooks (`services/archive_hooks.py`): a failed or slow archive write must never break or delay a scrape.

## 11. 🤝 Working With Sub-Agents and Reporting
- Read what a sub-agent changed before you report it as done. Do not accept an edited test as proof: if an agent changed a test to match new behaviour, check that the test still protects the real property.
- Describe the scraper honestly. Say exactly which layers ran (`docs/CASCADE_REPORT.md`) and which flags were set. A setting that is gated by another setting (for example `BROWSER_TOOL_ORDER` does nothing while `ENABLE_BROWSER_FALLBACK=false`) must be reported as having no effect. Never call a run "plain HTTP" when TLS-impersonating clients or a third-party reader (`r.jina.ai`) ran.
- Run pytest from `backend/` with an absolute `PYTHONPATH`; running it from the repo root imports a stray `Web-scraper/app` tree and fails.
- A coverage run starts a fresh Python process per chunk, so editing files during a run changes later chunks. Keep edits additive and guarded, and restart the backend only after the run ends.
- `npm run build` may stop first with a Next.js security advisory message; retry once. Do not run any `next upgrade` command without the owner's decision.
- Long jobs run as Windows scheduled tasks (`schtasks`), not as session background processes, because they die when a session resets.

## 12. 🔎 Store Search and Delivery Rules (owner's decisions, Oct 2026)
- **No store is contacted without a click.** Searching the stores starts only when the person presses Search; delivery reads start only from "Read delivery from the stores now" (`refresh=true`). Opening a page, scrolling, typing, an ordinary scrape or the scheduler never sends the person's PIN (or any postcode) to a store (`market_views.scrape_default_locations()` is empty on purpose).
- **No estimates, ever**: no courier, forwarder, duty or tax figure unless the store states it or the person typed it (with source and capture date). Missing parts are "not stated" with the reason and the total is incomplete. Example rate cards add no rows.
- **Another place is not the person's address.** The order is main address, other saved addresses (nearest first), capital city of the store's country; an answer for any other place is labelled and kept out of every total. Always say which address was used.
- **Saved searches keep a fixed format** (`services/search_archive.py`, see the README it writes into `search_results/`): never change a field name or meaning without bumping `schema_version`; search-card prices are `search_result_unverified` and never feed price history, alerts or totals.
- **Postcodes are personal data**: not in URLs, logs or fixtures; the PIN-lookup request lines are filtered from the log.

## 13. 🧪 UI Review Practice
- Use the Haiku critic and tester pattern (read-only agents, scored out of 10, defects with reproduction), but run only ONE agent in the Browser pane at a time, set the viewport explicitly before every measurement (desktop preset or 375), and re-check it after each navigation.
- Build the frontend from a clean `.next` with `NEXT_PUBLIC_API_URL` set (see CLAUDE.md) and verify the page really loads before asking a critic to look.
- A live store read needs the owner's explicit approval per product; prefer fixtures (patch `window.fetch` in the page to inject a response shape) to show a state that depends on a store's answer.
- Do not write patch scripts through Bash heredocs when they contain backslashes (they are collapsed); use the Write tool.
