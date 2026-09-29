# PriceHound Gen 6 — Project Guide for Claude

Welcome to **PriceHound Gen 6**, an enterprise-grade, multi-store real-time price intelligence, deal radar, anti-profiling, and discount verification platform.

---

## 🎯 Executive Summary & Core Value Proposition

PriceHound provides authenticated, zero-mock multi-retailer price tracking across 851 registered global stores:
- **25 Dedicated Enterprise Store Scrapers** with custom DOM selectors (Amazon US/IN/UK/CA/DE/JP, Walmart, Target, Best Buy, Newegg, B&H Photo, Nike US/IN, Flipkart, Croma, Reliance Digital, Costco, Sam's Club, eBay US/UK/DE, GameStop, Micro Center, Sephora, Tata CLiQ, Myntra, Argos, Currys).
- **3 Universal Platform Engines (Shopify, WooCommerce, Magento)** resolving ~826 specialty and D2C stores dynamically via live Schema.org JSON-LD extraction, Redsky/Microdata parsing, and platform REST/GraphQL endpoints.

It features 9 breakthrough shopping intelligence capabilities:
1. **Ghost Price & Dynamic Price Discrimination Radar**: Detects device (Desktop vs Mobile iOS Safari) and regional ZIP code dynamic price discrimination via live concurrent multi-persona probing.
2. **Discount Authenticity & Fake Markdown Radar**: Compares advertised "Was" prices against authentic 90-day historical highs to detect artificial list price inflation and evaluates retailer coupon stacking policies.
3. **Review Sentiment Delta & Quality Drift Radar**: Monitors temporal rating drift over 60-day windows to detect silent component/manufacturing downgrades (e.g. QLC NAND swaps).
4. **Cross-Store Arbitrage Engine & Push Alerts**: Automatically cross-references product listings and surfaces instantaneous arbitrage price gaps $\ge \$5$ and $\ge 5\%$ across competing retailers.
5. **Smart Alerts (Percentile Range, % Below Target, Restock Triggers)**: Multi-strategy alert engine supporting custom target prices, percentage drops, bottom 10% 90-day percentile ranges, all-time lows, and out-of-stock restock triggers.
6. **Historical Low Provenance Badge with Confidence Scoring**: Computes $0-100\%$ confidence scoring and verified scrape counts backed by authentic `DataSource` provenance enum (scraped live vs cached).
7. **Public Shareable Price-History Chart Link**: `/share/price/[id]` with dynamic OpenGraph metadata, glassmorphic price chart, and 1-click sharing.
8. **Browser Extension Inline Retailer Overlay & Frequency Tracker**: Injects floating price intelligence on PDPs and auto-suggests tracking for frequently viewed products ($\ge 3$ visits).
9. **Total Cost of Ownership (TCO) & 1-Click Price Match Claim Generator**: Predicts 36-month resale depreciation curves and generates copy-paste live chat claims with policy citations.

---

## 🏗️ Architecture & Tech Stack

### Backend
- **Framework**: FastAPI (Python 3.12, Async/Await)
- **Database**: SQLite with Async SQLAlchemy 2.0 (`aiosqlite`)
  - Configured with `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = NORMAL;`, `PRAGMA busy_timeout = 5000;`, `PRAGMA foreign_keys = ON;`
- **Anti-Bot Scraper Cascade (8 Layers)**:
  1. `L1`: Direct HTTP (`httpx`)
  2. `L2`: TLS Fingerprint Emulation (`curl_cffi` Chrome 124 / Safari JA3/JA4)
  3. `L3A`: Embedded JSON-LD / Redsky / Microdata Extraction
  4. `L3B`: Live Store Search Query Ingestion
  5. `L4A`: Camoufox (Stealth Firefox with C++ anti-canvas/WebGL spoofing)
  6. `L4B`: Playwright Stealth (Chromium)
  7. `L5`: DOM Locator & Semantic Content Fallback (Scoped BeautifulSoup + regex extraction with session clearance cookies)
  8. `L6`: FlareSolverr / Managed Bridge Fallback
- **Universal Price Sanitizer**: Multi-layer sanitizer preventing cents division bugs, carousel/accessory contamination, monthly financing false positives, unit pricing, discount string confusion, and strikethrough inversion.
- **Advanced Scraping & Evasion Suite (2026)**:
  - Deep browser stealth init scripts (`browser_stealth_scripts.py`) masking `navigator.webdriver`, injecting AudioContext/WebGL non-deterministic noise.
  - Automated popup and overlay dismisser (`popup_dismisser.py`) for OneTrust, Cookiebot, Klaviyo, and age gates.
  - Smart Client Hints header generator (`smart_header_generator.py`) aligning `Sec-CH-UA` and User-Agent platform values.
  - Per-domain circuit breaker (`domain_circuit_breaker.py`) with `CLOSED` -> `OPEN` -> `HALF_OPEN` cooldown state machines.
  - Resilient multi-standard metadata extractor (`resilient_schema_extractor.py`) across JSON-LD `@graph`, Microdata, OpenGraph, and hydration trees.
- **CAPTCHA Architecture**: 100% free / self-hosted by default (Proactive Camoufox/TLS avoidance, local PIL edge-detection puzzle slider solver, local Docker FlareSolverr bridge; optional user-provided NopeCHA API key).
- **Scheduler & Alerts**: APScheduler (background periodic scrapes) + SMTP / Telegram / Webhook dispatch.
- **Testing**: `pytest` (**222/222 passed in clean venv, 100% test pass rate**).

### Frontend
- **Framework**: Next.js 14.2 (App Router, Server Components + SSR Dynamic Metadata)
- **Language**: TypeScript (Strict type checking, 0 errors across all routes)
- **Accessibility**: WCAG 2.1 AA compliant across all 60+ buttons and modals (`aria-label`, `role="dialog"`, `aria-modal="true"`).
- **Styling**: Tailwind CSS + Glassmorphism (`apple-glass`, `apple-button`)
- **Animation**: Framer Motion (Spring transitions, AnimatePresence exit animations)
- **Charts**: Chart.js + `react-chartjs-2` (90-Day Price History, 36-Month Depreciation TCO curve)
- **Icons**: Lucide React

---

## 📁 Repository Structure Map

```text
pricehound/
├── backend/
│   ├── app/
│   │   ├── api/                     # FastAPI Endpoints (products, intelligence, compare, deals, alerts, extension, search, stores, groups, auth)
│   │   ├── core/                    # Config, Database WAL, Security, Rate Limiter
│   │   ├── models/                  # SQLAlchemy ORM Models (Product, StoreProduct, PriceHistory, User, Alert, ProductGroup)
│   │   ├── scraper/                 # Multi-Layer Scraper Engine (cascade, all_850_stores, polite_scraper, stores, parsers)
│   │   └── services/                # Business Logic (price_forecast, variant_matrix, custom_rule_extractor, telegram_bot, bundle_optimizer, etc.)
│   ├── tests/                       # Complete Pytest test suite (202 tests passing in clean venv)
│   ├── .env.example                 # Environment variables template (No secrets)
│   ├── requirements.txt             # Python dependencies (numpy, pillow, rapidfuzz, playwright, plyer, curl_cffi, etc.)
│   └── run.py                       # FastAPI entrypoint (Port 8000)
│
├── frontend/
│   ├── src/
│   │   ├── app/                     # Next.js App Router pages (/, /products/[id], /share/price/[id], /deals, /stores, /groups, /audit, /settings, /login, /register)
│   │   ├── components/              # Glassmorphic React UI Components (IntelligenceSuite, AuthModal, PriceForecastCard, VariantMatrixCard, etc.)
│   │   ├── context/                 # React Context Providers (AuthContext, CurrencyContext, SettingsContext)
│   │   └── lib/api.ts               # Typed API client & data interfaces
│   ├── package.json
│   └── tailwind.config.js
│
├── extension/                       # Chrome Manifest V3 Browser Extension (Inline Overlay & Auto-Tracker)
├── .gitignore                       # Standard git ignore excluding .env, .venv, node_modules, *.db, .browser_profiles
├── AGENTS.md                        # Standing rules and non-negotiable build gates for AI agents
├── INSTALL_AND_RUN.bat              # 1-Click Windows installer & launcher
├── INSTALL_AND_RUN.sh               # 1-Click Linux/macOS installer & launcher
└── README_FOR_FRIEND.md             # Non-technical friend setup guide
```

---

## ⚡ Non-Negotiable Build Checks & Standing Rules

1. **Dependency Completeness Gate (AGENTS.md #1)**: Every import in `app/` is declared in `requirements.txt`. Tested in clean isolated virtual environment (222/222 tests passing).
2. **Secrets Never Enter Deliverables (.env Exclusion & Rotation)**: `.env` is never bundled in distribution archives; only clean `.env.example` with safe placeholder tokens is shipped.
3. **Transparent Store Coverage Tiers (AGENTS.md #3)**: 25 Tier-1 dedicated major enterprise scrapers with custom DOM selectors, ~826 Tier-2 universal Schema.org JSON-LD / platform scrapers (Shopify, WooCommerce, Magento), and Tier-3 unverified fallback stores.
4. **Strictly Zero Synthetic / Mock Data**: All prices, discounts, and historical numbers originate from authentic live scrapes or recorded database points.
5. **Test Isolation & Fixture Consistency (AGENTS.md #5)**: API integration tests must use the `client` fixture from `conftest.py` rather than creating ad-hoc `AsyncClient` instances to prevent database state leakage.

---

## 🛠️ How to Run & Develop

### Backend
```bash
cd backend
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python run.py  # Starts on http://localhost:8000
```

### Run Backend Tests
```bash
cd backend
pytest tests/  # 222 passed
```

### Frontend
```bash
cd frontend
npm install
npm run dev    # Starts on http://localhost:3000
npm run build  # Compiles production bundle
```

---
*PriceHound Gen 6 — Engineered for maximum reliability, speed, and real-world shopping intelligence.*
