// PriceHound Gen 6 Content Script & Inline Retailer Overlay
// Handles:
// 1. Live page DOM extraction for popup ingestion
// 2. View-frequency tracker & Wishlist-to-Tracked auto-conversion prompt (>=3 visits)
// 3. Floating glassmorphic PriceHound Retailer Overlay badge

(function () {
  const BACKEND_URL = "http://127.0.0.1:8000";
  const currentUrl = window.location.href;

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

  // Only run overlay & tracker on potential e-commerce PDP pages
  const isEcomPage = /amazon\.|walmart\.|bestbuy\.|target\.|newegg\.|bhphotovideo\.|nike\.|flipkart\.|croma\.|reliancedigital\.|costco\.|ebay\./i.test(window.location.hostname);
  if (!isEcomPage) return;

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
      const resp = await fetch(`${BACKEND_URL}/api/v1/extension/quick-price?url=${encodeURIComponent(url)}`);
      if (!resp.ok) return;
      const data = await resp.json();

      injectPriceHoundBadge(data, showFrequentVisitPrompt, visitCount);
    } catch (err) {
      // Backend offline or local server not running — silent exit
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
    const dealRating = data?.deal_rating || "FAIR_PRICE";
    const currentPrice = data?.current_price ? `$${data.current_price.toFixed(2)}` : null;
    const historicalLow = data?.historical_low_90d ? `$${data.historical_low_90d.toFixed(2)}` : null;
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
          <span style="font-size: 18px; font-weight: 800; color: #38bdf8;">${currentPrice}</span>
          <span style="background: ${ratingBadgeColor}; color: white; padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 700; text-transform: uppercase;">${dealRating.replace('_', ' ')}</span>
        </div>
        <div style="font-size: 11px; color: #94a3b8; margin-bottom: 8px;">
          ${historicalLow ? `90-Day Low: <strong style="color: #e2e8f0;">${historicalLow}</strong>` : ''}
          ${data.confidence_label ? ` • ${data.confidence_label}` : ''}
        </div>
      `;

      if (bestComp && bestComp.price < (data.current_price || 0)) {
        const savings = (data.current_price - bestComp.price).toFixed(2);
        htmlContent += `
          <div style="background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 6px 10px; margin-bottom: 8px; font-size: 11px; color: #34d399;">
            💡 <strong>$${savings} Cheaper</strong> at ${bestComp.store_name} ($${bestComp.price.toFixed(2)})
          </div>
        `;
      }

      htmlContent += `
        <a href="http://localhost:3000/products/${data.product_id}" target="_blank" style="display: block; text-align: center; background: linear-gradient(135deg, #0284c7, #0369a1); color: white; text-decoration: none; padding: 6px 12px; border-radius: 8px; font-weight: 600; font-size: 11px;">
          View Full Intelligence Dashboard →
        </a>
      `;
    } else {
      htmlContent += `
        <div style="color: #cbd5e1; font-size: 12px; margin-bottom: 10px;">
          ${showFrequentVisitPrompt ? `👀 You've viewed this item <strong>${visitCount} times</strong>!` : 'Real-time price drop & deal tracker.'}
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
        const ingestResp = await fetch(`${BACKEND_URL}/api/v1/extension/ingest`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            url: window.location.href,
            title: document.title,
            html: document.documentElement.outerHTML
          })
        });
        const res = await ingestResp.json();
        if (res.success) {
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
