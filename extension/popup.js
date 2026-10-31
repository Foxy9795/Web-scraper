document.addEventListener("DOMContentLoaded", () => {
  const pageTitleEl = document.getElementById("pageTitle");
  const pageUrlEl = document.getElementById("pageUrl");
  const targetPriceEl = document.getElementById("targetPrice");
  const apiKeyEl = document.getElementById("apiKey");
  const trackBtn = document.getElementById("trackBtn");
  const statusBox = document.getElementById("statusBox");

  let currentTab = null;

  // The backend address: a stored setting, loopback http only (see PHQueue.normalizeBackendUrl); default is the owner's app backend on 8010.
  const backendUrlEl = document.getElementById("backendUrl");
  const backendHintEl = document.getElementById("backendHint");
  let backendUrl = PHQueue.DEFAULT_BACKEND_URL;
  chrome.storage.local.get("ph_backend_url", (stored) => {
    backendUrl = PHQueue.normalizeBackendUrl(stored && stored.ph_backend_url) || PHQueue.DEFAULT_BACKEND_URL;
    backendUrlEl.value = backendUrl;
  });
  backendUrlEl.addEventListener("change", () => {
    const clean = PHQueue.normalizeBackendUrl(backendUrlEl.value);
    if (!clean) {
      backendHintEl.textContent = "Not accepted. Use http://127.0.0.1:8010 (or localhost): this computer only.";
      return;
    }
    backendUrl = clean;
    backendUrlEl.value = clean;
    backendHintEl.textContent = "Saved: " + clean;
    chrome.storage.local.set({ ph_backend_url: clean });
  });

  // The dashboard address: a stored setting, this computer only (localhost / 127.0.0.1, any port). The header link is always shown, tracked or not.
  const dashboardUrlEl = document.getElementById("dashboardUrl");
  const dashboardHintEl = document.getElementById("dashboardHint");
  const openDashEl = document.getElementById("openDash");
  const findMoreEl = document.getElementById("findMoreLink");
  const DEFAULT_DASHBOARD = "http://localhost:3010";
  let dashboardUrl = DEFAULT_DASHBOARD;
  const cleanDashboard = (value) => {
    const m = /^(https?):\/\/(localhost|127\.0\.0\.1)(?::(\d{2,5}))?\/?$/i.exec(String(value || "").trim());
    return m ? m[1].toLowerCase() + "://" + m[2].toLowerCase() + (m[3] ? ":" + m[3] : "") : null;
  };
  chrome.storage.local.get("ph_dashboard_url", (stored) => {
    dashboardUrl = cleanDashboard(stored && stored.ph_dashboard_url) || DEFAULT_DASHBOARD;
    dashboardUrlEl.value = dashboardUrl;
    openDashEl.href = dashboardUrl;
  });
  dashboardUrlEl.addEventListener("change", () => {
    const clean = cleanDashboard(dashboardUrlEl.value);
    if (!clean) { dashboardHintEl.textContent = "Not accepted. Use http://localhost:3010: this computer only."; return; }
    dashboardUrl = clean;
    dashboardUrlEl.value = clean;
    openDashEl.href = clean;
    dashboardHintEl.textContent = "Saved: " + clean;
    chrome.storage.local.set({ ph_dashboard_url: clean });
  });

  // Remember the optional personal API key (stored locally in the browser profile only).
  chrome.storage.local.get("ph_api_key", (stored) => {
    if (stored && stored.ph_api_key) apiKeyEl.value = stored.ph_api_key;
  });
  apiKeyEl.addEventListener("change", () => {
    chrome.storage.local.set({ ph_api_key: apiKeyEl.value.trim() });
  });

  // Opt-in: add product pages visited on supported stores (content.js reads this setting). Off unless the user switches it on.
  const autoCaptureEl = document.getElementById("autoCapture");
  chrome.storage.local.get("ph_auto_capture", (stored) => {
    autoCaptureEl.checked = !!(stored && stored.ph_auto_capture);
  });
  autoCaptureEl.addEventListener("change", () => {
    chrome.storage.local.set({ ph_auto_capture: autoCaptureEl.checked });
  });

  // Auto-solve CAPTCHAs & Turnstile challenges in browser
  const autoSolveCaptchaEl = document.getElementById("autoSolveCaptcha");
  chrome.storage.local.get("ph_auto_solve_captcha", (stored) => {
    autoSolveCaptchaEl.checked = stored && stored.ph_auto_solve_captcha !== undefined ? !!stored.ph_auto_solve_captcha : true;
  });
  autoSolveCaptchaEl.addEventListener("change", () => {
    chrome.storage.local.set({ ph_auto_solve_captcha: autoSolveCaptchaEl.checked });
  });

  const autoQueueEl = document.getElementById("autoQueue");
  chrome.storage.local.get("ph_auto_queue", (stored) => { autoQueueEl.checked = !(stored && stored.ph_auto_queue === false); });
  autoQueueEl.addEventListener("change", () => { chrome.storage.local.set({ ph_auto_queue: autoQueueEl.checked }); });

  // Optional small price note on tracked pages (content.js reads this setting). Off unless switched on here.
  const pageCardEl = document.getElementById("pageCard");
  chrome.storage.local.get("ph_page_card", (stored) => { pageCardEl.checked = !!(stored && stored.ph_page_card); });
  pageCardEl.addEventListener("change", () => { chrome.storage.local.set({ ph_page_card: pageCardEl.checked }); });

  // What PriceHound knows about this page, and the same product at other stores (only real barcode matches; the server says why when there are none).
  const pageStatusEl = document.getElementById("pageStatus");
  const dashLinkEl = document.getElementById("dashLink");
  const elsewhereCard = document.getElementById("elsewhereCard");
  const elsewhereNote = document.getElementById("elsewhereNote");
  const elsewhereList = document.getElementById("elsewhereList");
  const money = (value, currency) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return "";
    const code = String(currency || "").toUpperCase();
    if (!/^[A-Z]{3}$/.test(code)) return n.toFixed(2);
    try { return new Intl.NumberFormat(undefined, { style: "currency", currency: code }).format(n); } catch (e) { return code + " " + n.toFixed(2); }
  };
  const ago = (iso) => {
    const t = Date.parse(iso || "");
    if (!Number.isFinite(t)) return "";
    const min = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (min < 1) return "just now";
    if (min < 60) return min + " min ago";
    if (min < 1440) return Math.round(min / 60) + " h ago";
    return Math.round(min / 1440) + " days ago";
  };
  async function getJson(path, url) {
    const headers = {};
    const apiKey = apiKeyEl.value.trim();
    if (apiKey) headers["X-API-Key"] = apiKey;
    const resp = await fetch(backendUrl + path + "?url=" + encodeURIComponent(url), { headers });
    if (!resp.ok) throw new Error("status " + resp.status);
    return resp.json();
  }
  async function loadPageInfo(url) {
    elsewhereCard.hidden = true;
    dashLinkEl.hidden = true;
    findMoreEl.hidden = true;
    if (!/^https?:\/\//i.test(url || "")) { pageStatusEl.textContent = "Open a store's product page to see what PriceHound knows about it."; return; }
    if (/^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?(?:\/|$)/i.test(url)) { pageStatusEl.textContent = "This is your PriceHound dashboard, not a store page. Open a product page on a store."; return; }
    try {
      const info = await getJson("/api/v1/extension/quick-price", url);
      if (!info.is_tracked) {
        pageStatusEl.textContent = "Not tracked yet. Press the button below to save this page's price.";
        return;
      }
      const readings = Number(info.readings) || 0;
      pageStatusEl.textContent = "Tracked. " + money(info.current_price, info.currency) + ", last read " + (ago(info.last_seen_at) || "earlier") + (info.source_label ? " (" + info.source_label + ")" : "") + (readings ? ", " + readings + " reading" + (readings === 1 ? "" : "s") : "") + ".";
      if (Number.isInteger(info.product_id)) {
        dashLinkEl.href = dashboardUrl + "/products/" + info.product_id;
        dashLinkEl.hidden = false;
        findMoreEl.href = dashboardUrl + "/products/" + info.product_id;
        findMoreEl.hidden = false;
      }
      const cmp = await getJson("/api/v1/extension/compare", url);
      elsewhereCard.hidden = false;
      elsewhereList.textContent = "";
      elsewhereNote.textContent = cmp.message || "PriceHound has not found this product at another store yet.";
      (cmp.others || []).forEach((o) => {
        const li = document.createElement("li");
        const left = document.createElement("span");
        left.textContent = o.store_name + ": " + money(o.price, o.currency);
        const right = document.createElement("span");
        right.className = "when";
        right.textContent = (ago(o.read_at) || "date unknown") + (o.source ? " · " + o.source : "");
        li.appendChild(left);
        li.appendChild(right);
        elsewhereList.appendChild(li);
      });
    } catch (e) {
      pageStatusEl.textContent = "Could not reach PriceHound to check this page (see the dot at the top).";
    }
  }

  // Connection pill: can this popup reach the PriceHound server (loopback only)?
  const connPill = document.getElementById("connPill");
  const connText = document.getElementById("connText");
  function checkConnection() {
    connPill.className = "pill";
    connText.textContent = "Checking...";
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 4000);
    fetch(backendUrl + "/api/v1/health", { signal: ctl.signal })
      .then((r) => { clearTimeout(timer); if (!r.ok) throw new Error("status " + r.status); connPill.className = "pill ok"; connText.textContent = "Connected"; })
      .catch(() => { clearTimeout(timer); connPill.className = "pill bad"; connText.textContent = "PriceHound is not running"; });
  }
  setTimeout(checkConnection, 150);
  backendUrlEl.addEventListener("change", () => setTimeout(checkConnection, 100));

  // Refresh tracked products in this browser (background.js runs the queue; progress is read from storage)
  const queueBtn = document.getElementById("queueBtn");
  const queueStatus = document.getElementById("queueStatus");
  const queueStopBtn = document.getElementById("queueStopBtn");
  const progressEl = document.getElementById("queueProgress");
  function renderQueue(state) {
    if (!state) return;
    const running = !!state.running;
    const stuck = PHQueue.isStaleRun(state, Date.now());
    queueBtn.disabled = running && !stuck;
    queueStopBtn.hidden = !running;
    queueStopBtn.textContent = stuck ? "Reset (it got stuck)" : "Stop";
    queueStopBtn.dataset.stuck = stuck ? "1" : "";
    progressEl.hidden = !running;
    progressEl.max = Math.max(1, state.total || 1);
    progressEl.value = state.index || 0;
    const results = Object.values(state.results || {});
    const read = results.filter((r) => r.reason === "ingested").length;
    if (running) queueStatus.textContent = (state.message || "Working...") + " (" + (state.index || 0) + " of " + (state.total || 0) + ")";
    else if (state.message) queueStatus.textContent = state.message + (results.length ? " " + read + " of " + results.length + " read." : "");
  }
  chrome.storage.local.get("ph_queue", (stored) => { renderQueue(stored && stored.ph_queue); checkStale(stored && stored.ph_queue); });
  setInterval(() => chrome.storage.local.get("ph_queue", (stored) => checkStale(stored && stored.ph_queue)), 5000);
  chrome.storage.onChanged.addListener((changes) => { if (changes.ph_queue) renderQueue(changes.ph_queue.newValue); });
  // The summary of the last finished run (background.js writes ph_last_run when a run ends; automatic or manual).
  const lastRunEl = document.getElementById("lastRun");
  function renderLastRun(run) {
    const text = PHQueue.formatLastRun(run);
    lastRunEl.textContent = text;
    lastRunEl.hidden = !text;
  }
  chrome.storage.local.get("ph_last_run", (stored) => renderLastRun(stored && stored.ph_last_run));
  chrome.storage.onChanged.addListener((changes) => { if (changes.ph_last_run) renderLastRun(changes.ph_last_run.newValue); });
  // Stop is saved in storage and handled by the background worker; if the worker does not answer (it was paused by the browser), the popup closes the run itself.
  function stopQueue() {
    queueStatus.textContent = "Stopping...";
    let answered = false;
    chrome.runtime.sendMessage({ type: "PH_QUEUE_STOP" }, () => { answered = !chrome.runtime.lastError; });
    setTimeout(() => {
      chrome.storage.local.get("ph_queue", (stored) => {
        const st = (stored && stored.ph_queue) || {};
        if (st.running && !answered) {
          chrome.storage.local.set({ ph_queue: Object.assign({}, st, { running: false, stopRequested: false, job: null, finishedAt: Date.now(), message: "Stopped." }) });
        }
      });
    }, 3000);
  }
  // A run marked running whose heartbeat stopped: ask the worker to pick it up; the button says Reset if it does not.
  function checkStale(state) {
    if (!state || !PHQueue.isStaleRun(state, Date.now())) return;
    chrome.runtime.sendMessage({ type: "PH_QUEUE_RECOVER" }, () => void chrome.runtime.lastError);
    queueStopBtn.textContent = "Reset (it got stuck)";
    queueStopBtn.dataset.stuck = "1";
  }
  function startQueue() {
    queueStatus.textContent = "Checking what is due...";
    chrome.runtime.sendMessage({ type: "PH_QUEUE_START" }, (res) => {
      if (chrome.runtime.lastError || !res) { queueStatus.textContent = "Could not start. Is PriceHound running? (see the dot at the top)"; return; }
      if (!res.ok) queueStatus.textContent = res.error || "Could not start.";
    });
  }
  queueStopBtn.addEventListener("click", () => {
    if (queueStopBtn.dataset.stuck) {
      queueStopBtn.dataset.stuck = "";
      chrome.runtime.sendMessage({ type: "PH_QUEUE_RESET" }, () => void chrome.runtime.lastError);
      chrome.storage.local.get("ph_queue", (stored) => chrome.storage.local.set({ ph_queue: Object.assign({}, (stored && stored.ph_queue) || {}, { running: false, stopRequested: false, job: null, message: "Reset." }) }));
      return;
    }
    stopQueue();
  });
  queueBtn.addEventListener("click", () => startQueue());

  // 1. Get current active tab
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (tabs && tabs.length > 0) {
      currentTab = tabs[0];
      pageTitleEl.textContent = currentTab.title || "Untitled Tab";
      pageUrlEl.textContent = currentTab.url || "";
      setTimeout(() => loadPageInfo(currentTab.url), 200);   // after the saved address and key have been read
    } else {
      pageTitleEl.textContent = "No active tab detected.";
    }
  });

  // 2. Track button click handler
  trackBtn.addEventListener("click", async () => {
    if (!currentTab || !currentTab.id) {
      showStatus("No active browser tab found.", "error");
      return;
    }

    trackBtn.disabled = true;
    trackBtn.textContent = "Reading this page...";
    showStatus("Reading rendered page DOM...", "loading");

    try {
      // Send message to content script
      chrome.tabs.sendMessage(currentTab.id, { action: "getPageData" }, async (response) => {
        if (chrome.runtime.lastError || !response || !response.html) {
          // If content script wasn't injected, try injecting it via scripting API
          try {
            const results = await chrome.scripting.executeScript({
              target: { tabId: currentTab.id },
              func: () => ({
                url: window.location.href,
                title: document.title,
                html: document.documentElement.outerHTML
              })
            });
            if (results && results[0] && results[0].result) {
              await sendPayloadToBackend(results[0].result);
            } else {
              showStatus("Could not extract page DOM. Please refresh the page.", "error");
              resetButton();
            }
          } catch (injectErr) {
            showStatus("Access restricted on this page (e.g. internal browser URL).", "error");
            resetButton();
          }
          return;
        }

        await sendPayloadToBackend(response);
      });
    } catch (e) {
      showStatus("Error: " + e.message, "error");
      resetButton();
    }
  });

  async function sendPayloadToBackend(pageData) {
    showStatus("Transmitting to PriceHound backend...", "loading");

    const targetPriceVal = targetPriceEl.value ? parseFloat(targetPriceEl.value) : null;

    try {
      const headers = { "Content-Type": "application/json" };
      const apiKey = apiKeyEl.value.trim();
      if (apiKey) headers["X-API-Key"] = apiKey;

      const resp = await fetch(backendUrl + "/api/v1/extension/ingest", {
        method: "POST",
        headers,
        body: JSON.stringify({
          url: pageData.url,
          title: pageData.title,
          html: pageData.html,
          target_price: targetPriceVal
        })
      });

      const data = await resp.json();

      if (resp.ok && data.success) {
        trackBtn.textContent = "Saved to PriceHound";
        trackBtn.style.background = "#10b981";
        const curr = data.currency || "USD";
        const priceStr = data.price != null ? Number(data.price).toFixed(2) : "N/A";
        showStatus(`🟢 Live Price: ${curr} ${priceStr} | Saved to PriceHound!`, "success");
        loadPageInfo(pageData.url);
      } else {
        showStatus(data.error || data.detail || "Failed to parse price from page.", "error");
        resetButton();
      }
    } catch (err) {
      showStatus("Could not connect to PriceHound server. Ensure the backend is running at " + backendUrl + ".", "error");
      resetButton();
    }
  }

  function showStatus(msg, type) {
    statusBox.textContent = msg;
    statusBox.className = "status " + type;
  }

  function resetButton() {
    trackBtn.disabled = false;
    trackBtn.textContent = "Track this page in PriceHound";
    trackBtn.style.background = "";
  }
});
