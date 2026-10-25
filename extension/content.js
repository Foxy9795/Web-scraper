// PriceHound Gen 6 Content Script & Inline Retailer Overlay
// Handles:
// 1. Live page DOM extraction for popup ingestion
// 2. View-frequency tracker & Wishlist-to-Tracked auto-conversion prompt (>=3 visits)
// 3. An optional small price note (popup switch, off by default): facts only, no ratings

(function () {
  const DASHBOARD_URL = "http://localhost:3010";   // last resort only: the server sends the real link (FRONTEND_URL)
  const currentUrl = window.location.href;

  // Everything that comes back from the backend ends up inside a retailer page, so it is treated as untrusted:
  // text is HTML-escaped and numbers are coerced before they are interpolated into the overlay markup.
  const escapeHtml = (value) =>
    String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[ch]));
  // Currency comes from the listing itself. An unknown currency prints the bare number: never a made-up "$".
  const formatMoney = (value, currency) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return null;
    const code = String(currency || "").toUpperCase();
    if (!/^[A-Z]{3}$/.test(code)) return n.toFixed(2);
    try {
      return new Intl.NumberFormat(undefined, { style: "currency", currency: code }).format(n);
    } catch (e) {
      return code + " " + n.toFixed(2);
    }
  };
  const ageText = (iso) => {
    const t = Date.parse(iso || "");
    if (!Number.isFinite(t)) return "";
    const mins = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (mins < 2) return "just now";
    if (mins < 120) return mins + " min ago";
    const hours = Math.round(mins / 60);
    return hours < 48 ? hours + " h ago" : Math.round(hours / 24) + " days ago";
  };

  // Backend calls are relayed through the background service worker (content scripts are bound by the page's
  // CORS policy; the worker has host permission for the local backend and attaches the optional API key).
  function backendRequest(path, { method = "GET", query = null, body = null } = {}) {
    return new Promise((resolve, reject) => {
      try {
        chrome.runtime.sendMessage({ type: "PH_FETCH", path, method, query, body }, (response) => {
          if (chrome.runtime.lastError || !response) {
            reject(new Error((chrome.runtime.lastError && chrome.runtime.lastError.message) || "No response"));
          } else {
            resolve(response);
          }
        });
      } catch (err) {
        reject(err);
      }
    });
  }

  // Listen for popup messages
  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === "getPageData") {
      try {
        const pageData = {
          url: window.location.href,
          title: document.title,
          html: document.documentElement.outerHTML
        };
        sendResponse(pageData);
      } catch (e) {
        sendResponse({ error: e.message });
      }
    }
    return true;
  });

  // Which stores this runs on is decided ONLY by the "matches" list in manifest.json (no second list here to forget).

  // Look the page up. A tracked page the server cannot refresh itself (or that went stale) is refreshed from what THIS browser is showing,
  // and (opt-in) an untracked product page is added. The small note below is separate: it is off unless the popup switch is on.
  checkAndInjectOverlay(currentUrl);
  checkAndAttemptCaptchaSolve();

  // In-Browser Assistive Solver for Turnstile and CAPTCHA challenges
  function checkAndAttemptCaptchaSolve() {
    try {
      if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) return;
      chrome.storage.local.get(["ph_auto_solve_captcha"], (stored) => {
        if (stored && stored.ph_auto_solve_captcha === false) return;

        // A. Turnstile detection & auto-click
        const cfFrame = document.querySelector('iframe[src*="challenges.cloudflare.com"], iframe[src*="turnstile"]');
        if (cfFrame) {
          setTimeout(() => {
            try {
              const rect = cfFrame.getBoundingClientRect();
              if (rect.width > 0 && rect.height > 0) {
                cfFrame.focus();
                const clickEvent = new MouseEvent("click", {
                  bubbles: true,
                  cancelable: true,
                  view: window,
                  clientX: rect.left + 32,
                  clientY: rect.top + (rect.height / 2)
                });
                cfFrame.dispatchEvent(clickEvent);
              }
            } catch (e) {}
          }, 800);
        }

        // B. reCAPTCHA anchor detection & auto-click
        const rcAnchor = document.querySelector('.recaptcha-checkbox, #recaptcha-anchor, [role="checkbox"][aria-labelledby*="recaptcha"]');
        if (rcAnchor && rcAnchor.getAttribute("aria-checked") !== "true") {
          setTimeout(() => {
            try { rcAnchor.click(); } catch (e) {}
          }, 600);
        }
      });
    } catch (e) {}
  }

  async function checkAndInjectOverlay(url) {
    try {
      const resp = await backendRequest("/api/v1/extension/quick-price", { query: { url } });
      if (!resp.ok || !resp.data) return;
      // The dashboard's "Open store" asked for this page to be read (fragment #pricehound=<listing id> and/or a request the dashboard bridge stored).
      // It is honoured only for a page that IS a tracked listing with exactly that id (asked of the local backend): a page cannot make the extension read anything else.
      if (resp.data.is_tracked && resp.data.listing_id && await ownerRequested(Number(resp.data.listing_id))) {
        readBecauseOwnerAsked(Number(resp.data.listing_id));
        return;
      }
      // A tracked page the server cannot refresh itself (or that went stale) is refreshed from what THIS browser is showing, at most every 30 minutes.
      if (resp.data.is_tracked && resp.data.needs_browser_refresh) refreshFromThisPage();
      // Opt-in (popup switch): a product page you visit that is not tracked yet is added from what THIS browser shows.
      else if (!resp.data.is_tracked) maybeAutoCapture();
      if (resp.data.is_tracked) showPageNoteIfWanted(resp.data);
    } catch (err) {
      // Backend offline or local server not running — silent exit
    }
  }

  function fragmentListingId() {
    const m = /(?:^#|&)pricehound=(\d{1,12})(?:&|$)/.exec(String((window.location && window.location.hash) || ""));
    return m ? Number(m[1]) : 0;
  }

  // True when the fragment names this listing, or the dashboard bridge stored an unexpired request for it (the entry is consumed).
  function ownerRequested(listingId) {
    return new Promise((resolve) => {
      if (fragmentListingId() === listingId) return resolve(true);
      try {
        chrome.storage.local.get(["ph_open_requests"], (r) => {
          const map = (r && r.ph_open_requests) || {};
          const until = Number(map[listingId]) || 0;
          if (until > Date.now()) {
            delete map[listingId];
            chrome.storage.local.set({ ph_open_requests: map });
            resolve(true);
          } else resolve(false);
        });
      } catch (e) {
        resolve(false);
      }
    });
  }

  function showReadNotice(text) {
    try {
      let root = document.getElementById("pricehound-read-notice");
      if (!root) {
        root = document.createElement("div");
        root.id = "pricehound-read-notice";
        root.style.position = "fixed";
        root.style.bottom = "16px";
        root.style.left = "16px";
        root.style.zIndex = "2147483647";
        root.style.background = "rgba(15, 23, 42, 0.95)";
        root.style.color = "#ffffff";
        root.style.padding = "8px 12px";
        root.style.borderRadius = "10px";
        root.style.fontSize = "12px";
        root.style.fontFamily = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";
        document.body.appendChild(root);
      }
      root.textContent = text;   // text only: never markup
    } catch (e) {
      // no notice
    }
  }

  // An ordinary read of the page this browser is showing (nothing is clicked, solved or hidden); a store showing a check stays for the person to handle.
  async function readBecauseOwnerAsked(listingId) {
    showReadNotice("PriceHound: reading this page...");
    try {
      if (window.history && window.history.replaceState && fragmentListingId()) window.history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (e) {
      // keep the address as it is
    }
    await waitForPriceSignal(8000);
    try {
      const resp = await backendRequest("/api/v1/extension/ingest", {
        method: "POST",
        body: { url: window.location.href, title: document.title, html: document.documentElement.outerHTML }
      });
      if (ingestSucceeded(resp)) showReadNotice("PriceHound: price read. The dashboard row updates by itself.");
      else {
        const why = resp && resp.data && resp.data.reason;
        showReadNotice(why === "variant_changed" ? "PriceHound: this page shows another variant than the tracked one; the stored price was kept."
          : "PriceHound: no price could be read here. If the store shows a check, handle it yourself, then reload.");
      }
    } catch (e) {
      showReadNotice("PriceHound: the local PriceHound server did not answer.");
    }
  }

  // The note appears only when the person switched it on in the popup, only on a page PriceHound already tracks, and not on a store
  // they closed it on in the last 7 days.
  function showPageNoteIfWanted(data) {
    try {
      chrome.storage.local.get(["ph_page_card", "ph_card_hidden"], (r) => {
        if (!r || !r.ph_page_card) return;
        const until = r.ph_card_hidden && r.ph_card_hidden[window.location.hostname];
        if (until && Number(until) > Date.now()) return;
        injectPriceHoundBadge(data);
      });
    } catch (e) {
      // storage unavailable: no note
    }
  }

  // Does this page declare ONE product? Structured data or product meta tags only: a category page or an article never counts, so the
  // opt-in auto-capture cannot send listing pages. (The server applies its own trust gate as well.)
  function looksLikeProductPage() {
    try {
      if (!document.querySelector) return false;
      if (document.querySelector('meta[property="og:type"][content*="product" i], meta[property="product:price:amount"], meta[property="og:price:amount"], [itemprop="price"]')) return true;
      const blocks = document.querySelectorAll ? document.querySelectorAll('script[type="application/ld+json"]') : [];
      for (const block of blocks) {
        if (/"@type"\s*:\s*(?:"(?:Product|ProductGroup|IndividualProduct)"|\[[^\]]*"Product")/.test(block.textContent || "")) return true;
      }
    } catch (e) {
      // markup we cannot inspect: not a product page
    }
    return false;
  }

  // Does the page carry a price signal yet? Client-rendered stores (BJ's, Lazada, Nordstrom, Olive Young) fill in their price, and the
  // structured data that proves it, some seconds after document_idle; reading earlier sends an empty page.
  function hasPriceSignal() {
    try {
      if (!document.querySelector) return false;
      if (document.querySelector('meta[property="product:price:amount"], meta[property="og:price:amount"], [itemprop="price"], [itemprop="offers"]')) return true;
      const blocks = document.querySelectorAll ? document.querySelectorAll('script[type="application/ld+json"]') : [];
      for (const block of blocks) {
        const t = block.textContent || "";
        if (/"@type"\s*:\s*"?(?:Product|ProductGroup|IndividualProduct)/.test(t) && /"(?:price|lowPrice|offers)"/.test(t)) return true;
      }
    } catch (e) {
      // markup we cannot inspect: no signal
    }
    return false;
  }

  // Resolves true as soon as a price signal shows up, false after maxMs (about what the queue waits for a page's own scripts).
  function waitForPriceSignal(maxMs = 5000, stepMs = 500) {
    return new Promise((resolve) => {
      let waited = 0;
      const look = () => {
        if (hasPriceSignal()) return resolve(true);
        if (waited >= maxMs) return resolve(false);
        waited += stepMs;
        setTimeout(look, stepMs);
      };
      look();
    });
  }

  const ingestSucceeded = (resp) => !!(resp && resp.ok && resp.data && resp.data.success);

  // The seen-time is written only after the server confirmed a price, so an empty first read (page not rendered yet) never locks the page out.
  function stampSeen(key, urlKey) {
    try {
      chrome.storage.local.get([key], (result) => {
        const seen = (result && result[key]) || {};
        seen[urlKey] = Date.now();
        chrome.storage.local.set({ [key]: seen });
      });
    } catch (e) {
      // Storage unavailable: skip.
    }
  }

  function maybeAutoCapture() {
    try {
      chrome.storage.local.get(["ph_auto_capture", "ph_auto_at"], async (result) => {
        if (!result || !result.ph_auto_capture) return;
        const urlKey = window.location.origin + window.location.pathname;
        const seen = result.ph_auto_at || {};
        if (Date.now() - (seen[urlKey] || 0) < 6 * 60 * 60 * 1000) return;   // at most once per page every 6 hours (counted from the last SUCCESS)
        if (!hasPriceSignal()) await waitForPriceSignal();   // client-rendered price: give the page its own ~5 s
        if (!looksLikeProductPage()) return;
        try {
          const resp = await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: { url: window.location.href, title: document.title, html: document.documentElement.outerHTML }
          });
          if (ingestSucceeded(resp)) stampSeen("ph_auto_at", urlKey);
        } catch (e) {
          // Backend offline: try again on a later visit.
        }
      });
    } catch (e) {
      // Storage unavailable: skip.
    }
  }

  function refreshFromThisPage() {
    const key = "ph_refresh_at";
    const urlKey = window.location.origin + window.location.pathname;
    try {
      chrome.storage.local.get([key], async (result) => {
        const seen = (result && result[key]) || {};
        if (Date.now() - (seen[urlKey] || 0) < 30 * 60 * 1000) return;   // counted from the last SUCCESS
        await waitForPriceSignal();   // send whatever is there after ~5 s; the server decides
        try {
          const resp = await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: { url: window.location.href, title: document.title, html: document.documentElement.outerHTML }
          });
          if (ingestSucceeded(resp)) stampSeen(key, urlKey);
        } catch (e) {
          // Backend offline: try again on a later visit.
        }
      });
    } catch (e) {
      // Storage unavailable: skip the silent refresh.
    }
  }

  // The dashboard link comes from the server (FRONTEND_URL). Only a loopback /products/<id> address is accepted; anything else falls back.
  function dashboardLink(data) {
    const id = Number(data && data.product_id) || 0;
    const given = String((data && data.dashboard_url) || "");
    if (/^http:\/\/(?:localhost|127\.0\.0\.1):\d{2,5}\/products\/\d+$/.test(given)) return given;
    return DASHBOARD_URL + "/products/" + encodeURIComponent(id);
  }

  function injectPriceHoundBadge(data) {
    if (document.getElementById("pricehound-overlay-root")) return;

    const root = document.createElement("div");
    root.id = "pricehound-overlay-root";
    root.style.position = "fixed";
    root.style.bottom = "16px";
    root.style.right = "16px";
    root.style.zIndex = "2147483647";
    root.style.fontFamily = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";

    const price = data && data.current_price ? formatMoney(data.current_price, data.currency) : null;
    const seen = data && data.last_seen_at ? `Last read ${ageText(data.last_seen_at)} · ${data.source_label || "PriceHound"}` : "";
    const n = Number(data && data.readings) || 0;
    const readings = n ? `${n} reading${n === 1 ? "" : "s"} so far` : "";
    const low = data && data.low_90d && data.low_90d.price ? formatMoney(data.low_90d.price, data.low_90d.currency) : null;

    const card = document.createElement("div");
    card.style.background = "rgba(15, 23, 42, 0.95)";
    card.style.border = "1px solid rgba(255, 255, 255, 0.15)";
    card.style.borderRadius = "12px";
    card.style.boxShadow = "0 12px 28px -12px rgba(0, 0, 0, 0.55)";
    card.style.color = "#ffffff";
    card.style.padding = "10px 12px";
    card.style.maxWidth = "260px";
    card.style.fontSize = "12px";
    card.style.lineHeight = "1.4";

    card.innerHTML = `
      <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 4px;">
        <span style="font-weight: 700; font-size: 12px; color: #e2e8f0;">PriceHound</span>
        <button id="ph-close-btn" title="Hide this note on this store for 7 days" aria-label="Hide this note on this store for 7 days" style="background: none; border: none; color: #94a3b8; cursor: pointer; font-size: 16px; line-height: 1; padding: 0 2px;">&times;</button>
      </div>
      <div style="font-size: 11px; color: #94a3b8; margin-bottom: 2px;">Saved price for this page</div>
      <div style="font-size: 18px; font-weight: 800; color: #38bdf8; margin-bottom: 4px;">${escapeHtml(price || "—")}</div>
      ${seen ? `<div style="font-size: 11px; color: #94a3b8;">${escapeHtml(seen)}</div>` : ""}
      ${readings ? `<div style="font-size: 11px; color: #94a3b8;">${escapeHtml(readings)}</div>` : ""}
      ${low ? `<div style="font-size: 11px; color: #cbd5e1;">Lowest in 90 days: <strong>${escapeHtml(low)}</strong></div>` : ""}
      <a href="${escapeHtml(dashboardLink(data))}" target="_blank" rel="noopener noreferrer" style="display: inline-block; margin-top: 6px; color: #60a5fa; font-size: 11px;">Open dashboard</a>
    `;
    root.appendChild(card);
    document.body.appendChild(root);

    document.getElementById("ph-close-btn")?.addEventListener("click", () => {
      try {
        chrome.storage.local.get(["ph_card_hidden"], (r) => {
          const hidden = (r && r.ph_card_hidden) || {};
          hidden[window.location.hostname] = Date.now() + 7 * 24 * 3600 * 1000;
          chrome.storage.local.set({ ph_card_hidden: hidden });
        });
      } catch (e) {
        // storage unavailable: it just closes for now
      }
      root.remove();
    });
  }
})();
