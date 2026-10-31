# PriceHound — Chrome / Edge Companion Extension

Track prices from any store page straight into your local PriceHound instance, and see an inline deal-rating
overlay on supported retailers.

## Install (30 seconds): Chrome, Edge, Brave

Chrome and Edge are both Chromium and take the same Manifest V3 package (version 6.4.0, Chrome/Edge 110 or newer).

1. Open `chrome://extensions/` (Chrome / Brave) or `edge://extensions/` (Edge).
2. Enable **Developer mode** (Edge: the "Developer mode" switch in the left column).
3. Click **Load unpacked** and select this `extension/` folder (or unzip `dist/pricehound-extension-6.4.0.zip` and select that folder).
4. Pin the **PriceHound** icon.

Build the zip (also what the Chrome Web Store and Edge Add-ons accept): `python extension/tools/build_extension.py all`
(regenerates the store list from `docs/TARGET_STORES.json`, the icons, and `extension/dist/`).

## Use

1. Make sure the backend is running (`http://127.0.0.1:8010` is the default).
2. Open a product page and click the extension icon, then **⚡ Track In PriceHound**.
   - Works on any store through the popup (it reads the rendered page of the tab you click on).
   - On the retailers listed in `manifest.json` (495 store patterns, the whole target list, including the bot-protected ones: Target, Best Buy, Walmart,
     New Balance, REI, JD Sports, Dick's, StockX and Indian stores such as Flipkart and Myntra) the extension can read the page you are on.
     `manifest.json` is the only list of stores: add a store there.
   - **Page note (off by default):** the popup switch "Show a small price note on pages I track" shows a small corner note on pages PriceHound already tracks:
     the saved price in its own currency, when and from where it was read, how many readings exist, and a "lowest in 90 days" line only when there are at least
     3 readings over 7+ days. No ratings, badges or confidence labels. The cross hides it on that store for 7 days; the link opens the dashboard (`FRONTEND_URL`, default `http://localhost:3010`).
   - **This product elsewhere:** the popup lists the same product at other tracked stores, newest reading first, only when the product has a real barcode.
   - **Auto-add (off by default):** the popup has a switch "Add product pages I visit automatically". With it on, a product page you open on a
     supported store is read from your browser and added (only pages whose markup declares one product; at most once per page every 6 hours).
     This is how the stores that refuse the PriceHound server (Home Depot, REI, H&M, Wayfair, Etsy and about 150 others in `docs/TARGET_STORES.json`)
     get covered. The server's scheduler leaves such a listing alone for 24 hours after the browser last read it.
   - Stores that block the PriceHound server are tracked **from your own browser**: the page you are viewing is what gets read.
     Their price is refreshed when you visit the page again; the popup and the optional note show "last read N min ago (your browser)".
3. **API key** — in local development the backend accepts the extension without credentials. If your server
   has guest access disabled (`ENVIRONMENT=production` or `PRICEHOUND_ALLOW_GUEST=false`), generate a personal
   key in *Settings → Personal API* and paste it into the popup. It is stored only in your browser profile.

## Testing

`node --test extension/tests/content.test.js` runs the overlay and auto-capture logic in a simulated page.
`python extension/tests/e2e_browser.py chromium msedge` loads the unpacked extension into a REAL Chromium and a REAL Microsoft Edge (Playwright) against a stub
backend and checks overlay, off-by-default auto-capture, the popup switch, one-time capture of a product page and refusal of a category page.
Branded Chrome 139+ refuses command-line extension loading, so for Chrome itself use the manual checklist: [TESTING.md](TESTING.md).

## Security notes

- Page HTML goes to **your own backend only** (`127.0.0.1:8010` by default, or the loopback address you set in the popup), and only (a) when you click Track in the popup, or
  (b) when you visit a page you ALREADY track and the backend says a refresh helps (a listing it cannot refresh itself, or one older than 24 h);
  (b) happens at most once per page every 30 minutes. A page you do not track is never sent.
- Otherwise the extension sends only the page *URL* to your own backend, to look up what it knows about the page.
- The server keeps a local copy of the newest 60 pages it was sent (data directory, `extension_pages/`, never uploaded) so a wrong price can be investigated; delete the folder any time.
- All backend calls from retailer pages are relayed through the extension's background service worker and are
  limited to two fixed paths (`/api/v1/extension/quick-price` and `/api/v1/extension/ingest`).
- Everything the backend returns is HTML-escaped before it is shown inside a retailer page.

## Refresh my tracked products here

For stores that refuse the PriceHound server. Press the button in the popup: the extension asks your local PriceHound which tracked products it could not refresh (`GET /api/v1/extension/due`: failed last time, never read, or older than 24 hours), then opens them **one at a time in your own browser** (15 s between pages, 60 s before the same store again, at most 50 per run). Each rendered page goes through the normal `/extension/ingest` (same trust gate and price-sanity rules as a server scrape) and the tab closes.

If a store shows a check (CAPTCHA, "verify you are human"), the run **stops on that page and leaves the tab open** for you to handle yourself; it never solves or hides a check. Press "Refresh my tracked products here" (Settings in the popup) again afterwards. Closing the popup does not stop it; the Stop button there does. Logic and its tests: `queue_logic.js`, `tests/queue_logic.test.js`.

**Automatic mode (off by default):** the popup switch *Refresh them automatically every 6 hours* runs the same queue while your browser is open (needs the `alarms` permission). It never starts while a run is active, never while a store's check is waiting for you, and not within about 5 hours of the last run.
