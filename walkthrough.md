# PriceHound Gen 6 — Architectural Overhaul & Complete Feature Suite

PriceHound Gen 6 is an enterprise-grade, multi-store real-time price intelligence, deal radar, anti-profiling, and discount verification platform built with zero synthetic fallbacks and stealth anti-bot scraping capabilities across 851 registered e-commerce retailers.

---

## 🏛️ System Architecture

```text
pricehound/
├── backend/
│   ├── app/
│   │   ├── api/                     # FastAPI Endpoints (products, intelligence, compare, deals, alerts, extension, search, stores, admin)
│   │   ├── core/                    # Async DB (SQLite WAL), security, configuration, rate limiter
│   │   ├── models/                  # SQLAlchemy 2.0 ORM Models (Product, StoreProduct, PriceHistory, User, Alert, ScrapeAttempt)
│   │   ├── scraper/                 # 8-Layer Anti-Bot Scraper Cascade (TLS Fingerprinting, Camoufox, Playwright Stealth, DOM Parsers)
│   │   └── services/                # Shopping Intelligence Radars (Cross-Store Arbitrage, Fake Discount Radar, Sentiment Drift, Deal Metrics)
│   ├── tests/                       # Pytest Suite (128/128 passed in clean venv, 100% pass rate)
│   ├── requirements.txt             # Complete dependencies (numpy, pillow, rapidfuzz, playwright, plyer, etc.)
│   └── run.py                       # FastAPI server entrypoint
│
├── frontend/                        # Next.js 14 App Router + Tailwind CSS + Glassmorphism (OLED True Black & Zinc)
│   ├── src/app/
│   │   ├── page.tsx                 # Main Catalog, Search & Live Ingestion Hub
│   │   ├── products/[id]/page.tsx   # Product Detail with Intelligence Suite & Provenance
│   │   ├── share/price/[id]/page.tsx# Public Shareable Price-History Chart with Dynamic OpenGraph
│   │   ├── deals/page.tsx           # Real-Time Steals & Authentic Discount Radar
│   │   ├── stores/page.tsx          # 851-Store Coverage Matrix (46 Dedicated + ~805 Universal)
│   │   ├── audit/page.tsx           # 8-Check Database Self-Audit Telemetry
│   │   └── settings/page.tsx        # Theme Studio & Currency Context Provider
│   └── src/components/
│       ├── IntelligenceSuite.tsx    # Multi-tab Shopping Intelligence Matrix
│       ├── DiscountAuthenticityRadar.tsx # Fake Discount Radar & Coupon Stacking Advisor
│       ├── QualityDriftRadar.tsx    # Review Sentiment Delta & Quality Downgrade Warning
│       ├── PriceChart.tsx           # 90-Day Authentic Price History Line Chart
│       ├── ProductHero.tsx          # Hero with Provenance Badge & Public Share Chart Trigger
│       └── SetAlertModal.tsx        # Smart Alert Modal (Target, % Drop, Bottom 10% Range, Restock)
│
├── extension/                       # Chrome Manifest V3 Extension (Overlay Radar & Auto-Tracker)
├── PriceHound_For_Claude.zip        # Production Distribution Package (Secrets excluded)
├── PriceHound_Gen6_Complete.zip     # Complete Production Deliverable (Secrets excluded)
├── AGENTS.md                        # Standing rules and non-negotiable build checks
├── CLAUDE.md                        # Guide for Claude code reviewer
└── .gitignore                       # Root gitignore protecting all secrets and binaries
```

---

## 🎨 OLED True Black & Titanium Redesign

- **100% OLED Pitch Black Canvas**: Eliminated all blue/navy tints (`#090d16`, `#0e121a`, `bg-slate-900`, `text-blue-400`, `border-blue-500`) and transitioned to an ultra-luxurious, deep OLED pitch black (`#000000`) and obsidian (`#09090b`) aesthetic.
- **Titanium Zinc Neutral Gradients**: Card surfaces use `#09090b` / `#121215`, subtle metallic zinc borders (`rgba(255,255,255,0.08)` / `#27272a`), and crisp white/silver typography.
- **Luminous Functional Accents**: Replaced harsh blue tags with radiant emerald (`#10b981`), amber gold (`#f59e0b`), and ruby red (`#ef4444`) status indicators.
- **Uncluttered & Spacious Layout**: Cleaned up element padding, category tabs, hero spotlight glow, and card density for an uncluttered and refined Apple Pro / Linear-grade interface.

### 1. Dependency Completeness Gate (Clean Virtual Environment)
- Installed fresh isolated `.clean_gate_venv` with `pip install -r requirements.txt`.
- Executed full test suite: **128/128 tests passed (100% green) in 15.11s**.
- Zero missing packages (`numpy`, `pillow`, `playwright`, `plyer`, `rapidfuzz`, etc. all validated).

### 2. Scraper Visibility & Architecture Upgrades
- **Real-World Saved HTML Fixture Suite**: Tested against real sanitized HTML snapshots (`newegg.html`, `amazon_us.html`, `bestbuy.html`, `walmart.html`, `nike.html`, `bhphoto.html`, `costco.html`) in CI/test runs.
- **Winning Selector Telemetry**: Every scrape records `winning_selector` and captures a localized `last_html_snapshot` for regression diffing.
- **Scrape Health Dashboard API (`/api/v1/admin/scrape-health`)**: Global and per-store telemetry reporting success rates, failure root cause distributions, last scrape timestamps, and winning selector frequencies.
- **Adaptive Fast-Path Layer Cache**: Remembers winning layers per domain to eliminate redundant cascade walks, paired with an initial cheap JSON-LD pre-pass.
- **Per-Domain Rate Limiting**: Asynchronous `DomainRateLimiter` ensures strict per-domain request spacing with human jitter (0.5s–1.5s).

### 3. Zero Secrets in Deliverables Gate
- Package audit verified `PriceHound_For_Claude.zip` and `PriceHound_Gen6_Complete.zip`:
  - `0` `.env` files.
  - `0` SQLite binaries (`*.db`, `*.sqlite3`).
  - `0` `node_modules` or `.venv` directories.
  - `requirements.txt`, `CLAUDE.md`, and `AGENTS.md` verified present and intact.

### 3. Store Coverage Transparency
- **46 Tier-1/Tier-2 Enterprise Retailers** with high-fidelity dedicated DOM selector overrides.
- **~805 Specialty & D2C Stores** resolved dynamically via live Schema.org JSON-LD extraction and universal platform drivers (Shopify, WooCommerce, Magento).

### 4. Frontend Next.js Production Build
- `npm run build` completed with **0 errors**:
  - All 8 routes statically pre-rendered / dynamically generated.
  - Full TypeScript strict type checks passed.

---

## 🚀 9 Completed Shopping Intelligence Capabilities

1. **Cross-Store Arbitrage Engine & Push Alerts** (`cross_store_arbitrage.py`):
   - Automatically compares product listings and surfaces instantaneous arbitrage gaps $\ge \$5$ and $\ge 5\%$.
2. **Discount Authenticity & Fake Markdown Radar** (`discount_authenticity.py`):
   - Flags inflated "Was" list prices against authentic 90-day peak selling prices and provides coupon stacking advice.
3. **Review Sentiment Delta & Quality Drift Radar** (`sentiment_drift.py`):
   - Tracks 60-day review rating deviations against historical baselines to flag silent component or manufacturing downgrades.
4. **Smart Alerts & Restock Engine** (`notifications.py`, `SetAlertModal.tsx`):
   - Supports Standard Target Price, `% Below Target`, `Bottom 10% Percentile Range`, `All-Time Low`, and `Restock Only` triggers.
5. **Historical Low Badge with Confidence Scoring** (`deal_metrics.py`, `ProductHero.tsx`):
   - Provenance confidence score ($0-100\%$) and verified scrape count backed by authentic `DataSource` enum.
6. **Public Shareable Price-History Page** (`/share/price/[id]`):
   - Dynamic OpenGraph metadata cards, glassmorphic price chart, and 1-click clipboard sharing.
7. **Chrome Extension Inline Retailer Overlay** (`extension/content.js`):
   - Injects floating PriceHound Radar overlay on retailer PDPs with live lowest prices, deal scores, and competitor savings.
8. **Wishlist-to-Tracked Auto-Conversion** (`extension/content.js`):
   - Tracks retailer page visit frequency in local storage and prompts 1-click tracking on $\ge 3$ visits.
9. **Total Cost of Ownership & 1-Click Price Match Claim Generator** (`depreciation.py`, `price_match.py`):
   - 36-month resale depreciation curve modeling and official retailer price-match dossier generation.
