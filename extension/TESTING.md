# Testing the extension in a real Chrome or Edge (10 minutes)

What is already verified without a browser: JavaScript syntax; the overlay logic (currency, escaping, refresh rule) in a simulated page
(`node --test extension/tests/content.test.js`); the server side (`backend/tests/test_extension_ingest.py`). What only a real Chrome can show is below.
Do these in order and write down which step first fails; that is all I need to fix it.

## Before you start
1. Start the backend: `cd backend && python run.py` (the backend listens on `127.0.0.1:8010`; the extension uses it by default). Open <http://127.0.0.1:8010/docs>; it must load.
2. In Chrome open `chrome://extensions` (Edge: `edge://extensions`), switch on **Developer mode**, click **Load unpacked**, choose the `extension` folder.
   Automated check already done for Chromium and Edge: `python extension/tests/e2e_browser.py chromium msedge`.
   Expected: a card "PriceHound — Real-Time Price Radar & Overlay 6.2.0" with **no red "Errors" button**. If an Errors button appears, click it and send me the text.
3. Click the puzzle-piece icon and pin PriceHound.

## A. Track a store that works for the server too (any Shopify store, e.g. a product on `fellowproducts.com`)
1. Open a product page. Click the PriceHound icon. The popup shows the page title and URL.
2. Click **Track In PriceHound**. Expected: green "Live Price: USD 25.00 | Saved to PriceHound!" (your number, the page's currency).
3. In the popup's Settings switch on "Show a small price note on pages I track", then reload the page. Expected: a small corner note showing the price **in the page's currency symbol**, "Last read ... · your browser", the number of readings, and a link to the dashboard. No badges or ratings. The cross hides it for 7 days on that store.
4. Click "Open dashboard": it opens `http://localhost:3010/products/<id>` (the address comes from the server's `FRONTEND_URL`). The frontend must be running.

## B. A store that blocks the server (this is the reason the extension exists): Target, Best Buy, New Balance, REI
1. Open a **product** page (Target: a `/p/.../-/A-12345678` page; if Target asks "press and hold", complete it yourself like any shopper).
2. Click the icon, then **Track In PriceHound**. Expected: the price of that product, with the right currency.
3. In the dashboard the listing shows the layer **BROWSER_EXTENSION**.

## B2. Auto-add (the switch is OFF until you turn it on)
1. Click the PriceHound icon: the switch "Add product pages I visit automatically" is unchecked. Visit a product page of a supported store: nothing is sent (no entry appears).
2. Turn the switch on, open a DIFFERENT product page of a store the server cannot read: within a few seconds it appears in the dashboard with layer **BROWSER_EXTENSION**.
3. Open a category page: nothing is added.

## C. Pages that must be refused
1. Open a **category** page (e.g. a store's "Shirts" listing) and click **Track**. Expected: a red message saying it could not confirm a price for a single product. Nothing appears in the dashboard.
2. Open a store's **Terms** page and click **Track**. Expected: the same refusal.

## D. Target price and refresh
1. On a product page, type a target price in the popup before clicking Track. Expected: the dashboard's Alerts page lists an alert for that product with your number.
2. Wait an hour (or ignore this step): revisit a product you tracked from the browser. Expected: it refreshes silently; the card's "Seen in your browser" time resets.

## E. Privacy check (30 seconds)
1. `chrome://extensions` → PriceHound → **Details** → "Site access". Expected: it lists only the stores in `manifest.json`; the extension itself can contact only `127.0.0.1` / `localhost` on port 8010.
2. Open DevTools → Network on a store page. Expected: the page HTML is sent only to your own backend on loopback (`127.0.0.1:8010` by default), and only after you click Track or when a product you already track needs a refresh.

## What this does NOT do
* It cannot refresh prices while you are not browsing. Stores that block the server are updated only when you visit them. The dashboard says "Seen in your browser · N ago" so the age is always visible.
* It does not click through CAPTCHAs or human checks for you.
