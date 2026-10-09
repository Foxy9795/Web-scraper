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

## 7. 🧱 Honest Data
- Prices, history and telemetry come from real scrapes only — never synthesize rows (no "backfill" scripts that invent attempts).
- Implausible readings are held/flagged and excluded from historical statistics (`services/price_sanity.py`).

## 8. 🚫 No Invented Values (enforced by a test)
- An unknown price, shipping cost, seller, condition, stock state, rating or title stays **unknown (`None`)**. Never fall back to a literal
  (`... else 4.99`, `price = parsed or 49.99`, `rating=4.5`) or to placeholder text ("Marketplace Merchant", "Tracked Product", "Standard Delivery (2-4 days)").
- `backend/tests/test_no_fabricated_values.py` scans `app/scraper`, `app/services` and `app/api` and fails on these patterns. Fix the code; only add to its `ALLOW`
  list for a policy constant or a blocklist, with a written reason.
- Scraper tooling (owner's decision, Oct 2026): browser-grade fetching for **public product pages** is in scope and is used on purpose: TLS impersonation (curl_cffi),
  stealth browsers (Camoufox, patchright, zendriver), the NopeCHA free tier, FlareSolverr. Keep the boundary: never log in to a store, never get around a paywall or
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
