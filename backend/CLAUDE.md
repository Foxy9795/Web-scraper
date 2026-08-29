# PriceHound Gen 6 — Project Guide for Claude

Welcome to **PriceHound Gen 6**, an enterprise-grade, multi-store real-time price intelligence, deal radar, and anti-profiling platform.

---

## 🎯 Executive Summary & Core Value Proposition

PriceHound provides authenticated, zero-mock multi-retailer price tracking across 851 registered global stores:
- **46 Tier-1/Tier-2 Enterprise Retailers** with high-fidelity dedicated DOM selector overrides (Amazon US/IN/UK/CA/DE/JP, Walmart, Target, Best Buy, Newegg, B&H Photo, Nike, Flipkart, Croma, Reliance Digital, Costco, Sam's Club, eBay, etc.).
- **~805 Specialty & D2C Stores** resolved dynamically via live Schema.org JSON-LD extraction, Redsky/Microdata parsing, and universal platform drivers (Shopify, WooCommerce, Magento).

It features 5 breakthrough intelligence capabilities:
1. **Ghost Price & Dynamic Price Discrimination Radar**: Detects device (Desktop vs Mobile iOS Safari) and regional ZIP code dynamic price discrimination via live concurrent multi-persona probing.
2. **1-Click Price Match Guarantee Claim Generator**: Official retailer policy matcher (Best Buy, Target, Walmart, Home Depot, Staples) that validates model parity and generates copy-paste live chat support claim scripts.
3. **Global Geo-Arbitrage & Import Duty Radar**: Compares landed costs across 7 international markets (US, JP, DE, UK, IN, CA, AU) factoring in live FX, international shipping, HS tariffs, and tourist VAT tax refund deductions.
4. **Shrinkflation & Spec Metric Cost Radar**: Dissects hardware/package specs to compute authentic unit metric costs (`$/GB`, `$/VRAM`, `$/Hz`, `$/100g`) and detects silent component downgrades (e.g. QLC NAND swap).
5. **Total Cost of Ownership (TCO) & Resale Depreciation Engine**: Models 3-year secondary market value retention curves and predicts the optimal resell exit window and net monthly cost of use.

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
  5. `L4A`: Camoufox (Stealth Firefox with anti-canvas/WebGL spoofing)
  6. `L4B`: Playwright Stealth (Chromium)
  7. `L5`: Scrapling / DrissionPage Adaptive DOM locators
- **Scheduler & Alerts**: APScheduler (background periodic scrapes) + SMTP / Telegram / Webhook dispatch.
- **Testing**: `pytest` (107/107 passed, 100% test pass rate).

### Frontend
- **Framework**: Next.js 14.2 (App Router, Server Components + SSR Dynamic Metadata)
- **Language**: TypeScript (Strict type checking, 0 errors)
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
│   │   ├── api/                     # FastAPI Endpoints (products, intelligence, compare, deals, alerts, search, stores)
│   │   ├── core/                    # Config, Database WAL, Security, Rate Limiter
│   │   ├── models/                  # SQLAlchemy ORM Models (Product, StoreProduct, PriceHistory, User, Alert)
│   │   ├── scraper/                 # Multi-Layer Scraper Engine (cascade, all_850_stores, polite_scraper, stores, parsers)
│   │   └── services/                # Business Logic (ghost_pricing, price_match, geo_arbitrage, spec_intelligence, depreciation)
│   ├── tests/                       # Complete Pytest test suite (107 tests passing)
│   ├── .env.example                 # Environment variables template (No secrets)
│   ├── requirements.txt             # Python dependencies (includes numpy, pillow, rapidfuzz, playwright, etc.)
│   └── run.py                       # FastAPI entrypoint (Port 8000)
│
├── frontend/
│   ├── src/
│   │   ├── app/                     # Next.js App Router pages (/, /products/[id], /deals, /stores, /audit, /settings)
│   │   ├── components/              # Glassmorphic React UI Components (IntelligenceSuite, GhostPriceRadar, PriceMatch, GeoArbitrage, etc.)
│   │   ├── context/                 # React Context Providers (CurrencyContext, SettingsContext)
│   │   └── lib/api.ts               # Typed API client & data interfaces
│   ├── package.json
│   └── tailwind.config.js
│
├── .gitignore                       # Standard git ignore excluding .env, .venv, node_modules, *.db
├── INSTALL_AND_RUN.bat              # 1-Click Windows installer & launcher
├── INSTALL_AND_RUN.sh               # 1-Click Linux/macOS installer & launcher
└── README_FOR_FRIEND.md             # Non-technical friend setup guide
```

---

## ⚡ Key Invariants & Design Rules

1. **Strictly Zero Synthetic / Mock Data**: All prices, currencies, and stock availability must originate from genuine live store scraping or real historical recordings.
2. **No "Selling Price" Label**: Strictly use "Price", "Current Price", or "Lowest Tracked Price".
3. **Multi-Currency Normalization**: All alert triggers and cross-store percentiles normalize to the user's preferred currency before computing thresholds.
4. **React Hooks Integrity**: In all frontend components, hooks must execute unconditionally before any early returns.
5. **No Secret In Repo**: Never commit `.env` with active credentials. Always use `.env.example`.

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
pytest tests/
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
