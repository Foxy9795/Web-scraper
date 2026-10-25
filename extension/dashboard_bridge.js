// PriceHound dashboard bridge. Runs ONLY on the local dashboard (see manifest.json), never on a store.
// The dashboard's "Open store" posts {type:"PRICEHOUND_OPEN_REQUEST", listingId}; this remembers that id for 10 minutes so the store tab's content script
// can read that page in the owner's own browser. It also answers a ping so the dashboard knows the extension is installed.
// The id alone authorises nothing: the content script acts only when the page is a tracked listing with exactly that id.
(function () {
  const ORIGIN = window.location.origin;
  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.origin !== ORIGIN) return;
    const d = ev.data;
    if (!d || typeof d !== "object") return;
    if (d.type === "PRICEHOUND_PING") {
      window.postMessage({ type: "PRICEHOUND_PONG" }, ORIGIN);
    } else if (d.type === "PRICEHOUND_OPEN_REQUEST") {
      const id = Number(d.listingId);
      if (!Number.isInteger(id) || id <= 0) return;
      try {
        chrome.storage.local.get(["ph_open_requests"], (r) => {
          const map = (r && r.ph_open_requests) || {};
          const now = Date.now();
          Object.keys(map).forEach((k) => { if (Number(map[k]) <= now) delete map[k]; });
          map[id] = now + 10 * 60 * 1000;
          chrome.storage.local.set({ ph_open_requests: map }, () => window.postMessage({ type: "PRICEHOUND_OPEN_ACK", listingId: id }, ORIGIN));
        });
      } catch (e) {
        // storage unavailable: no acknowledgement, the dashboard falls back to the fragment alone
      }
    }
  });
})();
