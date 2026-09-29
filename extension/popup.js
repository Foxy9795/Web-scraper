document.addEventListener("DOMContentLoaded", () => {
  const pageTitleEl = document.getElementById("pageTitle");
  const pageUrlEl = document.getElementById("pageUrl");
  const targetPriceEl = document.getElementById("targetPrice");
  const trackBtn = document.getElementById("trackBtn");
  const statusBox = document.getElementById("statusBox");

  let currentTab = null;

  // 1. Get current active tab
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (tabs && tabs.length > 0) {
      currentTab = tabs[0];
      pageTitleEl.textContent = currentTab.title || "Untitled Tab";
      pageUrlEl.textContent = currentTab.url || "";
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
    trackBtn.innerHTML = "<span>⏳ Extracting Live Data...</span>";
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
      const resp = await fetch("http://127.0.0.1:8000/api/v1/extension/ingest", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          url: pageData.url,
          title: pageData.title,
          html: pageData.html,
          target_price: targetPriceVal
        })
      });

      const data = await resp.json();

      if (resp.ok && data.success) {
        trackBtn.innerHTML = "<span>✅ Ingested Successfully!</span>";
        trackBtn.style.background = "#10b981";
        const curr = data.currency || "USD";
        const priceStr = data.price != null ? Number(data.price).toFixed(2) : "N/A";
        showStatus(`🟢 Live Price: ${curr} ${priceStr} | Saved to PriceHound!`, "success");
      } else {
        showStatus(data.error || data.detail || "Failed to parse price from page.", "error");
        resetButton();
      }
    } catch (err) {
      showStatus("Could not connect to PriceHound server. Ensure backend is running on port 8000.", "error");
      resetButton();
    }
  }

  function showStatus(msg, type) {
    statusBox.textContent = msg;
    statusBox.className = "status " + type;
  }

  function resetButton() {
    trackBtn.disabled = false;
    trackBtn.innerHTML = "<span>⚡ Track In PriceHound</span>";
    trackBtn.style.background = "";
  }
});
