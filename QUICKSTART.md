# PriceHound Gen 6 — Quickstart Guide

PriceHound Gen 6 is a personal, multi-store price-comparison and tracking system.

## Monorepo Architecture

```
pricehound/
├── backend/       # FastAPI, SQLAlchemy 2.0 (async), 5-Layer Cascade, Store Parsers, SQLite/Postgres
├── frontend/      # Next.js 14 App Router, Tailwind CSS, Recharts, Dark Mode
├── desktop/       # PyWebView shell with Tkinter fallback
├── extension/     # Chrome MV3 extension for 1-click live DOM ingestion
└── launch_all.bat # Master one-click startup script for all components
```

---

## ⚡ Quick Start

### 1. One-Click Launch (Windows)
Double-click `launch_all.bat` or run:
```cmd
launch_all.bat
```
This automatically launches:
- **FastAPI Backend:** [http://127.0.0.1:8000](http://127.0.0.1:8000) (Docs at `/docs`)
- **Next.js Frontend:** [http://127.0.0.1:3000](http://127.0.0.1:3000)
- **Desktop Companion App:** Native PyWebView window

---

## 🧪 Running Automated Tests

Run the full backend test suite:
```cmd
cd backend
.venv\Scripts\python.exe -m pytest -v
```

### Verified Test Suite
- `test_api.py`: Route tests for search, products, alerts, vault, and extension ingest.
- `test_cascade.py`: 5-layer cascade fallback simulation and challenge page detection.
- `test_parsers.py`: Full HTML fixtures for Amazon, Walmart, Best Buy, Flipkart, Target, Costco, Sam's Club, Newegg, Nike, etc.
- `test_universal_engines.py`: Shopify, WooCommerce, Magento, BigCommerce detection and endpoint extractors.
- `test_jsonld.py`: Schema.org `@type: "Product"` and `@type: "Offer"` universal extraction.
- `test_vault_and_geo.py`: Session vault CRUD and geo-proxy country routing.
- `test_models.py`: SQLAlchemy 2.0 async model relations and cascade deletions.
- `test_security.py`: Production `SECRET_KEY` validation and strict CORS allowlist.

---

## 🔌 Installing the Chrome MV3 Extension
1. Open Chrome/Brave/Edge and navigate to `chrome://extensions/`
2. Enable **Developer mode** in the top right
3. Click **Load unpacked** and select the `pricehound/extension` directory
4. Pin the 🐕 extension icon and click **"Send This Page to PriceHound"** on any store page.
