// PriceHound dashboard bridge. Runs ONLY on the local dashboard (see manifest.json), never on a store.
// The dashboard's "Open store" posts {type:"PRICEHOUND_OPEN_REQUEST", listingId}; this remembers that id for 10 minutes so the store tab's content script
// can read that page in the owner's own browser. It also answers a ping so the dashboard knows the extension is installed.
// The dashboard can ask for the state of the refresh queue with {type:"PRICEHOUND_STATUS_REQUEST"}; the answer is
// {type:"PRICEHOUND_STATUS_REPLY", lastRun, autoEveryMinutes, nextAutoRunAt}: values only, no URLs and no page content.
// The id alone authorises nothing: the content script acts only when the page is a tracked listing with exactly that id.
//
// Message type names (a classic content script cannot export them; the frontend uses the same strings):
//   PRICEHOUND_PING            -> PRICEHOUND_PONG
//   PRICEHOUND_OPEN_REQUEST    -> PRICEHOUND_OPEN_ACK   ({listingId})
//   PRICEHOUND_STATUS_REQUEST  -> PRICEHOUND_STATUS_REPLY
(function () {
  const MESSAGE = Object.freeze({
    PING: "PRICEHOUND_PING",
    PONG: "PRICEHOUND_PONG",
    OPEN_REQUEST: "PRICEHOUND_OPEN_REQUEST",
    OPEN_ACK: "PRICEHOUND_OPEN_ACK",
    STATUS_REQUEST: "PRICEHOUND_STATUS_REQUEST",
    STATUS_REPLY: "PRICEHOUND_STATUS_REPLY",
    RUN_REQUEST: "PRICEHOUND_RUN_REQUEST",
    RUN_REPLY: "PRICEHOUND_RUN_REPLY",
  });
  const ORIGIN = window.location.origin;

  // Only plain values leave this bridge: text is cut to a short length, numbers and times are checked.
  const isoOrNull = (v) => (typeof v === "string" && Number.isFinite(Date.parse(v)) ? v : null);
  const numberOrNull = (v) => (Number.isFinite(Number(v)) && v !== null && v !== "" ? Number(v) : null);
  const shortText = (v, max) => String(v == null ? "" : v).slice(0, max);
  function cleanRun(run) {
    if (!run || typeof run !== "object") return null;
    const failures = Array.isArray(run.failures) ? run.failures.slice(0, 5) : [];
    return {
      source: run.source === "auto" ? "auto" : "manual",
      startedAt: isoOrNull(run.startedAt),
      finishedAt: isoOrNull(run.finishedAt),
      total: Number(run.total) || 0,
      rowsRead: Number(run.rowsRead) || 0,
      rowsFailed: Number(run.rowsFailed) || 0,
      failures: failures.map((f) => ({ host: shortText(f && f.host, 100), reason: shortText(f && f.reason, 120) })),
    };
  }

  // Asks the service worker for the schedule (only the worker can read the timer), then answers with the saved last run.
  function answerStatus() {
    const reply = (schedule) => {
      try {
        chrome.storage.local.get(["ph_last_run"], (r) => {
          window.postMessage({
            type: MESSAGE.STATUS_REPLY,
            lastRun: cleanRun(r && r.ph_last_run),
            autoEveryMinutes: schedule.autoEveryMinutes,
            nextAutoRunAt: schedule.nextAutoRunAt,
          }, ORIGIN);
        });
      } catch (e) {
        window.postMessage({ type: MESSAGE.STATUS_REPLY, lastRun: null, autoEveryMinutes: null, nextAutoRunAt: null }, ORIGIN);
      }
    };
    const none = { autoEveryMinutes: null, nextAutoRunAt: null };
    try {
      chrome.runtime.sendMessage({ type: "PH_QUEUE_STATUS" }, (res) => {
        if (chrome.runtime.lastError || !res || typeof res !== "object") return reply(none);
        reply({ autoEveryMinutes: numberOrNull(res.autoEveryMinutes), nextAutoRunAt: isoOrNull(res.nextAutoRunAt) });
      });
    } catch (e) {
      reply(none);
    }
  }

  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.origin !== ORIGIN) return;
    const d = ev.data;
    if (!d || typeof d !== "object") return;
    if (d.type === MESSAGE.PING) {
      let version = null;
      try { version = String(chrome.runtime.getManifest().version).slice(0, 20); } catch (e) { /* unknown */ }
      window.postMessage({ type: MESSAGE.PONG, version }, ORIGIN);      // the version lets the dashboard say when this extension is older than it
    } else if (d.type === MESSAGE.RUN_REQUEST) {
      // "Verify now" on the dashboard: starts the extension's own refresh queue (the same one its popup starts); values only come back
      try {
        chrome.runtime.sendMessage({ type: "PH_QUEUE_START" }, (res) => {
          window.postMessage({ type: MESSAGE.RUN_REPLY, started: !chrome.runtime.lastError && !!res }, ORIGIN);
        });
      } catch (e) {
        window.postMessage({ type: MESSAGE.RUN_REPLY, started: false }, ORIGIN);
      }
    } else if (d.type === MESSAGE.OPEN_REQUEST) {
      const id = Number(d.listingId);
      if (!Number.isInteger(id) || id <= 0) return;
      try {
        chrome.storage.local.get(["ph_open_requests"], (r) => {
          const map = (r && r.ph_open_requests) || {};
          const now = Date.now();
          Object.keys(map).forEach((k) => { if (Number(map[k]) <= now) delete map[k]; });
          map[id] = now + 10 * 60 * 1000;
          chrome.storage.local.set({ ph_open_requests: map }, () => window.postMessage({ type: MESSAGE.OPEN_ACK, listingId: id }, ORIGIN));
        });
      } catch (e) {
        // storage unavailable: no acknowledgement, the dashboard falls back to the fragment alone
      }
    } else if (d.type === MESSAGE.STATUS_REQUEST) {
      answerStatus();
    }
  });
})();
