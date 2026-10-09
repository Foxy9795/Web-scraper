// PriceHound Gen 6 Content Script & Inline Retailer Overlay
// Handles:
// 1. Live page DOM extraction for popup ingestion
// 2. View-frequency tracker & Wishlist-to-Tracked auto-conversion prompt (>=3 visits)
// 3. Floating glassmorphic PriceHound Retailer Overlay badge

(function () {
  const DASHBOARD_URL = "http://localhost:3000";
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

  // 1. Track Visit Frequency (Wishlist-to-Tracked auto-conversion)
  try {
    const storageKey = "view_counts";
    chrome.storage.local.get([storageKey], (result) => {
      const counts = result[storageKey] || {};
      const urlKey = window.location.origin + window.location.pathname;
      const currentCount = (counts[urlKey] || 0) + 1;
      counts[urlKey] = currentCount;
      chrome.storage.local.set({ [storageKey]: counts });

      if (currentCount >= 3) {
        checkAndInjectOverlay(currentUrl, true, currentCount);
      } else {
        checkAndInjectOverlay(currentUrl, false, currentCount);
      }
    });
  } catch (e) {
    // Storage access fallback
    checkAndInjectOverlay(currentUrl, false, 1);
  }

  // 2. Fetch Tracked Price & Inject Overlay Badge
  async function checkAndInjectOverlay(url, showFrequentVisitPrompt, visitCount) {
    try {
      const resp = await backendRequest("/api/v1/extension/quick-price", { query: { url } });
      if (!resp.ok || !resp.data) return;

      injectPriceHoundBadge(resp.data, showFrequentVisitPrompt, visitCount);
      // A tracked page the server cannot refresh itself (or that went stale) is refreshed from what THIS browser is showing, at most every 30 minutes.
      if (resp.data.is_tracked && resp.data.needs_browser_refresh) refreshFromThisPage();
      // Opt-in (popup switch): a product page you visit that is not tracked yet is added from what THIS browser shows.
      else if (!resp.data.is_tracked) maybeAutoCapture();
    } catch (err) {
      // Backend offline or local server not running — silent exit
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

  function maybeAutoCapture() {
    try {
      chrome.storage.local.get(["ph_auto_capture", "ph_auto_at"], async (result) => {
        if (!result || !result.ph_auto_capture || !looksLikeProductPage()) return;
        const seen = result.ph_auto_at || {};
        const urlKey = window.location.origin + window.location.pathname;
        if (Date.now() - (seen[urlKey] || 0) < 6 * 60 * 60 * 1000) return;   // at most once per page every 6 hours
        seen[urlKey] = Date.now();
        chrome.storage.local.set({ ph_auto_at: seen });
        try {
          await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: { url: window.location.href, title: document.title, html: document.documentElement.outerHTML }
          });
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
        const seen = result[key] || {};
        if (Date.now() - (seen[urlKey] || 0) < 30 * 60 * 1000) return;
        seen[urlKey] = Date.now();
        chrome.storage.local.set({ [key]: seen });
        try {
          await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: { url: window.location.href, title: document.title, html: document.documentElement.outerHTML }
          });
        } catch (e) {
          // Backend offline: try again on a later visit.
        }
      });
    } catch (e) {
      // Storage unavailable: skip the silent refresh.
    }
  }

  function injectPriceHoundBadge(data, showFrequentVisitPrompt, visitCount) {
    if (document.getElementById("pricehound-overlay-root")) return;

    const root = document.createElement("div");
    root.id = "pricehound-overlay-root";
    root.style.position = "fixed";
    root.style.bottom = "24px";
    root.style.right = "24px";
    root.style.zIndex = "2147483647";
    root.style.fontFamily = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";

    const isTracked = data && data.is_tracked;
    const dealRating = String(data?.deal_rating || "FAIR_PRICE");
    const currentPrice = data?.current_price ? formatMoney(data.current_price, data.currency) : null;
    const historicalLow = data?.historical_low_90d ? formatMoney(data.historical_low_90d, data.currency) : null;
    const seenLine = data?.last_seen_at ? `Seen in ${data.source_label || "PriceHound"} · ${ageText(data.last_seen_at)}` : "";
    const bestComp = data?.best_competitor;

    let ratingBadgeColor = "#3b82f6";
    if (dealRating === "STEAL" || dealRating === "GREAT_DEAL") ratingBadgeColor = "#10b981";
    if (data?.is_all_time_low) ratingBadgeColor = "#059669";

    const card = document.createElement("div");
    card.style.background = "rgba(15, 23, 42, 0.92)";
    card.style.backdropFilter = "blur(16px)";
    card.style.WebkitBackdropFilter = "blur(16px)";
    card.style.border = "1px solid rgba(255, 255, 255, 0.15)";
    card.style.borderRadius = "16px";
    card.style.boxShadow = "0 20px 40px -15px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(255, 255, 255, 0.08)";
    card.style.color = "#ffffff";
    card.style.padding = "14px 18px";
    card.style.maxWidth = "320px";
    card.style.fontSize = "13px";
    card.style.lineHeight = "1.4";
    card.style.transition = "transform 0.2s ease, opacity 0.2s ease";

    let htmlContent = `
      <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
        <div style="display: flex; align-items: center; gap: 6px; font-weight: 700; font-size: 13px; color: #f8fafc;">
          <span style="font-size: 16px;">🐕</span> PriceHound Radar
        </div>
        <button id="ph-close-btn" style="background: none; border: none; color: #94a3b8; cursor: pointer; font-size: 16px; padding: 0 4px;">&times;</button>
      </div>
    `;

    if (isTracked) {
      htmlContent += `
        <div style="display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px;">
          <span style="font-size: 18px; font-weight: 800; color: #38bdf8;">${escapeHtml(currentPrice || "—")}</span>
          <span style="background: ${ratingBadgeColor}; color: white; padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 700; text-transform: uppercase;">${escapeHtml(dealRating.replace(/_/g, " "))}</span>
        </div>
        <div style="font-size: 11px; color: #94a3b8; margin-bottom: 8px;">
          ${historicalLow ? `90-Day Low: <strong style="color: #e2e8f0;">${escapeHtml(historicalLow)}</strong>` : ""}
          ${data.confidence_label ? ` • ${escapeHtml(data.confidence_label)}` : ""}
        </div>
        ${seenLine ? `<div style="font-size: 10px; color: #64748b; margin-bottom: 8px;">${escapeHtml(seenLine)}</div>` : ""}
      `;

      // Only compare like with like: a competitor priced in another currency is never subtracted from this price.
      if (bestComp && String(bestComp.currency || "") === String(data.currency || "") && Number(bestComp.price) < Number(data.current_price || 0)) {
        const savings = formatMoney(Number(data.current_price) - Number(bestComp.price), data.currency);
        htmlContent += `
          <div style="background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 6px 10px; margin-bottom: 8px; font-size: 11px; color: #34d399;">
            💡 <strong>${escapeHtml(savings)} Cheaper</strong> at ${escapeHtml(bestComp.store_name)} (${escapeHtml(formatMoney(bestComp.price, bestComp.currency))})
          </div>
        `;
      }

      htmlContent += `
        <a href="${DASHBOARD_URL}/products/${encodeURIComponent(Number(data.product_id) || 0)}" target="_blank" rel="noopener noreferrer" style="display: block; text-align: center; background: linear-gradient(135deg, #0284c7, #0369a1); color: white; text-decoration: none; padding: 6px 12px; border-radius: 8px; font-weight: 600; font-size: 11px;">
          View Full Intelligence Dashboard →
        </a>
      `;
    } else {
      htmlContent += `
        <div style="color: #cbd5e1; font-size: 12px; margin-bottom: 10px;">
          ${showFrequentVisitPrompt ? `👀 You've viewed this item <strong>${escapeHtml(Number(visitCount) || 0)} times</strong>!` : "Real-time price drop &amp; deal tracker."}
        </div>
        <button id="ph-track-now-btn" style="width: 100%; background: linear-gradient(135deg, #0ea5e9, #0284c7); color: white; border: none; padding: 8px 12px; border-radius: 8px; font-weight: 600; font-size: 12px; cursor: pointer;">
          🐕 1-Click Track Price Drops
        </button>
      `;
    }

    card.innerHTML = htmlContent;
    root.appendChild(card);
    document.body.appendChild(root);

    // Event handlers
    document.getElementById("ph-close-btn")?.addEventListener("click", () => {
      root.remove();
    });

    document.getElementById("ph-track-now-btn")?.addEventListener("click", async () => {
      const btn = document.getElementById("ph-track-now-btn");
      if (btn) btn.innerText = "⏳ Ingesting & Tracking...";
      try {
        const ingestResp = await backendRequest("/api/v1/extension/ingest", {
          method: "POST",
          body: {
            url: window.location.href,
            title: document.title,
            html: document.documentElement.outerHTML
          }
        });
        const res = ingestResp.data || {};
        if (ingestResp.ok && res.success) {
          if (btn) {
            btn.style.background = "#10b981";
            btn.innerText = "✅ Tracked Successfully!";
          }
          setTimeout(() => {
            root.remove();
            checkAndInjectOverlay(window.location.href, false, 1);
          }, 1200);
        } else {
          if (btn) btn.innerText = "❌ Ingestion failed";
        }
      } catch (e) {
        if (btn) btn.innerText = "❌ Server offline";
      }
    });
  }
})();
