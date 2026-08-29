# Standing Rules for AI Agents & Contributors (Non-Negotiable)

Any AI assistant or contributor modifying PriceHound must strictly follow these 5 non-negotiable rules:

---

## 1. 🛡️ Dependency Completeness Gate (Clean Venv Verification)
- Any import used anywhere in `backend/app/` must be explicitly listed in `backend/requirements.txt` with appropriate version constraints.
- Before claiming the test suite passes, the agent must verify imports against `requirements.txt` or execute tests from a fresh clean virtualenv without leftover packages.
- Zero undocumented third-party dependencies allowed (e.g. `numpy`, `pillow`, `playwright`, `plyer`, `curl_cffi`, `rapidfuzz`).

---

## 2. 🔒 Secrets Never Enter Deliverables (.env Exclusion & Rotation)
- `.env` must NEVER be included in any `.zip` archive, commit, or review bundle.
- Root `.gitignore` and `backend/.gitignore` must explicitly ignore `.env`, `.env.*`, and `.env.local` (while allowing `*.env.example`).
- `.env.example` must contain unpopulated, safe placeholder credentials only.
- If any secret key was previously shipped in a bundle, treat it as compromised and rotate it immediately.

---

## 3. 📊 Transparent Store Coverage Tiers (No Inflated Claims)
- Store coverage must NEVER be broadly advertised as "dedicated scrapers for all N stores" if only a subset have dedicated DOM selectors.
- Always provide the explicit 3-tier breakdown:
  1. **Tier 1 (Dedicated Custom DOM Selectors)**: 25 major enterprise retailers (Amazon US/IN/UK/CA/DE/JP, Walmart, Target, Best Buy, Newegg, B&H, Nike US/IN, Flipkart, Croma, Reliance Digital, Costco, Sam's Club, eBay US/UK/DE, GameStop, Micro Center, Sephora, Tata CLiQ, Myntra, Argos, Currys).
  2. **Tier 2 (Universal Schema.org JSON-LD & Platform Engines)**: ~826 specialty, D2C, and independent retailers resolved dynamically via standard Microdata/JSON-LD, Redsky, and Shopify/WooCommerce/Magento platform scrapers.
  3. **Tier 3 (Unverified / Fallback Fall-through)**: Catalog stores pending individual endpoint verification.

---

## 4. 🧪 No Self-Certification & Reproducible Verification
- Never claim "all issues resolved" without providing raw, reproducible test logs, clean compilation output, and exact verification commands.
- External reviewers and automated gates re-run all tests from a clean state.

---

## 5. 🔌 Test Isolation & Fixture Consistency (No Ad-Hoc AsyncClient Construction)
- All API integration tests MUST use the injected `client` fixture from `tests/conftest.py` rather than constructing their own `AsyncClient(transport=ASGITransport(app=app))`.
- The `client` fixture in `conftest.py` properly overrides `get_db` to point to the isolated in-memory test database. Ad-hoc client construction bypasses the fixture override and hits the default database configuration on disk, leading to test isolation leaks and unrepeatable test runs.

