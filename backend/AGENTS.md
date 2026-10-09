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
