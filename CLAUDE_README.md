# PriceHound Gen 6 — Project Architecture & Guide for Claude

Welcome! This is **PriceHound Gen 6**, an enterprise-grade, multi-store real-time price tracker and competitor intelligence application with a multi-tier anti-bot scraping cascade, Next.js frontend, FastAPI backend, and Chrome extension.

---

## 🏗️ Repository Layout

```
pricehound/
├── backend/
│   ├── app/
│   │   ├── api/                  # FastAPI routers (products, search, tracking, export, health)
│   │   ├── core/                 # Config (settings), security, database setup (SQLAlchemy/SQLite WAL)
│   │   ├── db/                   # Models, session management, database migrations
│   │   ├── scraper/              # Anti-bot scraping cascade & extraction engine
│   │   │   ├── cascade.py        # 8-Layer scraper cascade with zero-latency fast path
│   │   │   ├── parsers/          # Store-specific parsers (Amazon, Best Buy, Walmart, Flipkart, etc.)
│   │   │   ├── antibot_detector.py # WAF diagnostic triage (Cloudflare, Kasada, Akamai, DataDome)
│   │   │   ├── ad_blocker.py     # Network route filter aborting ads & trackers
│   │   │   ├── pacer.py          # Humanized Bezier mouse curves & CDP stealth init script
│   │   │   ├── adaptive_locator.py # Next.js/Nuxt hydration parser & semantic text fallback
│   │   │   ├── autoscaled_pool.py # Dynamic concurrency scaler based on system loop lag
│   │   │   ├── browser_profile_storage.py # Persistent browser user_data_dir storage
│   │   │   ├── polite_scraper.py # Domain rate limiter with Scrapy-style AutoThrottle
│   │   │   └── proxy_rotator.py  # Geo-aware proxy pool manager with quarantine scoring
│   │   └── services/             # Currency FX converter, image resolution, notification alerts
│   └── tests/                    # 202 comprehensive pytest unit and integration tests (100% green)
├── frontend/
│   ├── src/                      # Next.js 14 / React dashboard (Tailwind CSS, Lucide icons)
│   │   ├── components/           # UI components (ProductCard, Navbar, PriceChart, Settings, AuthModal)
│   │   └── app/                  # Main dashboard, bundles, deals, and tracking views
├── extension/                    # Chrome Manifest V3 Browser Extension
├── desktop/                      # Desktop application packaging
└── launch_all.bat                # Unified launcher for backend and frontend
```

---

## ⚡ Key Architectural Invariants & Rules

1. **Strictly Zero Synthetic / Mock Data**: NEVER generate synthetic prices, random placeholder numbers, fake ratings, or stock placeholder images. All data must be authentic from store responses or return an honest gap.
2. **Never Display "Selling Price"**: The label "Selling Price" must never appear in the UI; use "Price", "Current Price", or "Best Deal".
3. **Multi-Tier Scraping Cascade**:
   - `L1_HTTPX` / `L2_CURL_CFFI` (Fast Path with TLS JA3/JA4 impersonation)
   - `L3A_JSON_LD` / `L3B_STORE_SEARCH` / `L3C_META_SEARCH` (Zero-browser fast resolvers)
   - `L4_CAMOUFOX` / `L4_PLAYWRIGHT` (Engine-level C++ stealth & persistent profiles)
4. **Exact Model Discrimination**: Strict validation ensures alphanumeric hardware codes (e.g. Sony WH-1000XM5 vs WH-CH720N) are never mismatched.
5. **Autothrottling & Autoscaling**: Concurrency dynamically scales (2–12 workers) based on event-loop lag, and request delays adaptively space out based on server response latency.

---

## 🧪 Testing & Execution

- **Backend**: Run `python -m pytest` from `backend/` (202 tests, 100% green).
- **Backend API**: Run `uvicorn app.main:app --port 8000` (FastAPI).
- **Frontend Dashboard**: Run `npm run dev` or `npm start` from `frontend/` (Port 3000).
