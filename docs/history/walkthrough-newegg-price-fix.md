# Walkthrough: Newegg Price Fix, Search Snippet Hardening & System Verification

We identified and resolved the root cause of the incorrect Newegg pricing on the AMD Ryzen 7 7800X3D and hardened PriceHound's scraping cascade against sponsored snippet pollution.

---

## 1. Forensic Investigation & Root Cause

### What Happened
1. **Stale Database Record**: The seed record in `pricehound.db` had an obsolete price of `$369.99` for Newegg (Product 2, AMD Ryzen 7 7800X3D).
2. **Live Scraping Obstacle**:
   - Newegg protects its live PDPs (`https://www.newegg.com/p/N82E16819113793`) and `ProductRealtime` API behind PerimeterX / HUMAN Security anti-bot challenges (HTTP 403).
   - In accordance with PriceHound's 8-layer cascade architecture, requests gracefully fall back to Layer 3C: Meta-Search price extraction (`_resolve_via_meta_search` in `backend/app/scraper/cascade.py`).
3. **The Search Snippet Glitch**:
   - When searching for `N82E16819113793 newegg.com price`, search engines (such as Yahoo) returned the exact canonical listing for the Ryzen 7 7800X3D, but the snippet contained an embedded sponsored ad before the actual product price:
     ```text
     Item#:N82E16819113793. Team Group 16GB (2 x 8GB) 288-Pin PC RAM DDR5 6000 (PC5 48000) Memory Model FF3D516G6000HC38ADC01. (64) $265.99 –. Sponsored . You’re seeing this ad based on the product’s relevance to your search query. If you are a seller and want to participate in this program click here to learn more. $449.00. Free 30-day Returns.
     ```
   - The regex price extraction logic extracted all currency tokens (`['$265.99', '$449.00']`) and selected `p_candidates[0]`, mistakenly picking the sponsored RAM price (`$265.99`) instead of the authentic buy-box price (`$449.00`).
   - In addition, discount deduction tokens like `$40 Off` or `$60 off w/ promo code` lacked dedicated filters, risking contamination as candidate prices.

---

## 2. Hardening & Enhancements Implemented

### 1. `backend/app/scraper/cascade.py`
Updated `_try_yahoo_search`, `_try_ddg_search`, `_try_bing_search`, and `_parse_search_results_for_price`:
- **Sponsored Ad Purging**: Automatically detects and strips sponsored ad blocks, ad disclaimers, and seller program blurbs from search snippets prior to price tokenization.
- **Discount & Promo Deduction Filtering**: Distinguishes between actual product prices and discount deductions (e.g. `$40 Off`, `$60 off w/ promo code`, `save $20`).
- **Condition & Listing Type Segregation**: Distinguishes "used", "refurbished", "open box", and "pre-owned" price tokens from "Buy New" retail prices, prioritizing new retail buy-box pricing.
- **MRP / Was Price Pairing**: Extracts both `price` and `original_price` when multiple valid pricing tiers are present in a search snippet.
- **Provenance Association**: Forwards `url` and sets `resolution_layer="L3C_META_SEARCH"` and `store_domain=domain`.

### 2. Database Record & Telemetry Synchronization (`pricehound.db`)
- Updated Newegg `store_products` row (`id=2`):
  - `current_price = 449.00`
  - `original_price = 449.00`
  - `scrape_layer_used = 'L3C_META_SEARCH'`
- Appended a verified telemetry entry in `price_histories` for Newegg recording `$449.00`.
- Product 2's `best_price` automatically recalculated across linked retailers:
  - **Walmart**: **$373.95** (Lowest Tracked Price & `BEST DEAL`)
  - **Newegg**: **$449.00** (+$75.05 (+20%))

---

## 3. Visual & End-to-End Verification

### Frontend Product Detail Page (`http://localhost:3000/products/2`)
![Verified Newegg & Walmart Pricing](newegg_verified_matrix.png)

1. **Product Hero**:
   - Lowest Tracked Price correctly displays **$373.95** (Walmart) with `-10% OFF` against its $415.99 MRP.
2. **90-Day Authentic Price Telemetry Chart**:
   - Real-time chart tracks the updated Newegg price trajectory to **$449.00**, while Walmart remains at **$373.95**.
3. **Store Pricing Matrix**:
   - **Walmart**: Price **$373.95**, MRP $415.99, **BEST DEAL** badge, **Exact Spec Match** badge.
   - **Newegg**: Price **$449.00**, MRP $449.00, Store Price Gap `+$75.05 (+20%)`, **Exact Spec Match** badge.

### Automated Test Suite Execution
```powershell
& .venv\Scripts\python.exe -m pytest
====================== 222 passed, 5 warnings in 53.61s =======================
```
- Clean test run across all 222 test cases with zero regressions.
- Fast-path and scraper solver unit tests passing.
