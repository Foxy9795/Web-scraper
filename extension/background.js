// PriceHound — Background Service Worker
//
// Content scripts run under the *retailer page's* origin, so a direct fetch() to the local PriceHound
// backend is subject to CORS (and the backend only allows its own dashboard origins). The service worker
// is not, because manifest.json grants it host permission for the backend. All backend traffic from page
// context therefore goes through this worker.

const BACKEND_URL = "http://127.0.0.1:8000";
// Only these backend paths may be reached through the relay, so a compromised page cannot turn the
// extension into a general-purpose local-network proxy.
const ALLOWED_PATHS = new Set(["/api/v1/extension/quick-price", "/api/v1/extension/ingest"]);

chrome.runtime.onInstalled.addListener(() => {
  console.log("[PriceHound] Background worker initialized.");
});

async function getApiKey() {
  try {
    const stored = await chrome.storage.local.get("ph_api_key");
    return (stored && stored.ph_api_key) || "";
  } catch (e) {
    return "";
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  // Only accept messages coming from this extension's own scripts.
  if (!sender || sender.id !== chrome.runtime.id || !message || message.type !== "PH_FETCH") {
    return false;
  }

  (async () => {
    try {
      const target = new URL(message.path, BACKEND_URL);
      if (target.origin !== BACKEND_URL || !ALLOWED_PATHS.has(target.pathname)) {
        sendResponse({ ok: false, status: 0, error: "Path not allowed" });
        return;
      }
      if (message.query) {
        Object.entries(message.query).forEach(([k, v]) => target.searchParams.set(k, String(v)));
      }
      const headers = { "Content-Type": "application/json" };
      const apiKey = await getApiKey();
      if (apiKey) headers["X-API-Key"] = apiKey;

      const resp = await fetch(target.toString(), {
        method: message.method === "POST" ? "POST" : "GET",
        headers,
        body: message.method === "POST" ? JSON.stringify(message.body || {}) : undefined,
      });
      let data = null;
      try {
        data = await resp.json();
      } catch (e) {
        data = null;
      }
      sendResponse({ ok: resp.ok, status: resp.status, data });
    } catch (err) {
      sendResponse({ ok: false, status: 0, error: String(err && err.message ? err.message : err) });
    }
  })();

  return true; // keep the message channel open for the async response
});
