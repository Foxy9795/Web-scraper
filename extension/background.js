// PriceHound — Background Service Worker
//
// Content scripts run under the *retailer page's* origin, so a direct fetch() to the local PriceHound
// backend is subject to CORS (and the backend only allows its own dashboard origins). The service worker
// is not, because manifest.json grants it host permission for the backend. All backend traffic from page
// context therefore goes through this worker.

const BACKEND_URL = "http://127.0.0.1:8000";
// Only these backend paths may be reached through the relay, so a compromised page cannot turn the
// extension into a general-purpose local-network proxy.
const ALLOWED_PATHS = new Set(["/api/v1/extension/quick-price", "/api/v1/extension/ingest", "/api/v1/extension/due"]);
importScripts("queue_logic.js");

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


// ── Refresh my tracked products in this browser ─────────────────────────────────────────────────────────────
// For stores that refuse the PriceHound server. The user starts it from the popup; pages open one at a time in the user's own browser
// (their normal session), the rendered page goes to the local PriceHound through the same ingest as everything else, and the tab closes.
// A store that shows a check (CAPTCHA, "verify you are human") STOPS the run on that page: the person handles it, nothing here solves or hides it.

let queueStop = false;
let queueRunning = false;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function setQueueState(patch) {
  const current = (await chrome.storage.local.get("ph_queue")).ph_queue || {};
  const next = Object.assign({}, current, patch);
  await chrome.storage.local.set({ ph_queue: next });
  return next;
}

async function relay(path, method, body, query) {
  const target = new URL(path, BACKEND_URL);
  if (target.origin !== BACKEND_URL || !ALLOWED_PATHS.has(target.pathname)) return { ok: false, status: 0, data: null };
  if (query) Object.entries(query).forEach(([k, v]) => target.searchParams.set(k, String(v)));
  const headers = { "Content-Type": "application/json" };
  const apiKey = await getApiKey();
  if (apiKey) headers["X-API-Key"] = apiKey;
  const resp = await fetch(target.toString(), { method, headers, body: method === "POST" ? JSON.stringify(body || {}) : undefined });
  let data = null;
  try { data = await resp.json(); } catch (e) { data = null; }
  return { ok: resp.ok, status: resp.status, data };
}

async function patientSleep(ms) {
  // short slices with a cheap extension API call keep the service worker alive during the pauses
  let left = ms;
  while (left > 0 && !queueStop) {
    const slice = Math.min(left, 8000);
    await sleep(slice);
    left -= slice;
    await chrome.storage.local.get("ph_queue");
  }
}

function waitForTabComplete(tabId, timeoutMs) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (ok) => { if (done) return; done = true; chrome.tabs.onUpdated.removeListener(listener); clearTimeout(timer); resolve(ok); };
    const listener = (id, info) => { if (id === tabId && info.status === "complete") finish(true); };
    const timer = setTimeout(() => finish(false), timeoutMs);
    chrome.tabs.onUpdated.addListener(listener);
    chrome.tabs.get(tabId, (tab) => { if (!chrome.runtime.lastError && tab && tab.status === "complete") finish(true); });
  });
}

function readTab(tabId) {
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, { action: "getPageData" }, (response) => {
      resolve(chrome.runtime.lastError || !response || !response.html ? null : response);
    });
  });
}

async function runQueue(items) {
  if (queueRunning) return;
  queueRunning = true;
  queueStop = false;
  const lastOpened = {};
  let ingested = 0, unreadable = 0;
  try {
    await setQueueState({ running: true, needsYou: null, total: items.length, index: 0, ingested: 0, unreadable: 0, message: "Starting..." });
    for (let i = 0; i < items.length && !queueStop; i++) {
      const item = items[i];
      if (!PHQueue.isOpenable(item.url)) { unreadable++; continue; }
      await setQueueState({ index: i + 1, message: "Waiting before " + PHQueue.hostOf(item.url) });
      await patientSleep(PHQueue.waitBefore(item.url, lastOpened, Date.now()));
      if (queueStop) break;
      lastOpened[PHQueue.hostOf(item.url)] = Date.now();
      await setQueueState({ message: "Reading " + PHQueue.hostOf(item.url) });
      const tab = await chrome.tabs.create({ url: item.url, active: false });
      const loaded = await waitForTabComplete(tab.id, 60000);
      if (loaded) await patientSleep(5000);   // let the page's own scripts fill in the price
      const page = loaded ? await readTab(tab.id) : null;
      if (page && PHQueue.looksLikeChallenge(page.html)) {
        await chrome.tabs.update(tab.id, { active: true });
        await setQueueState({ running: false, needsYou: { url: item.url, host: PHQueue.hostOf(item.url) }, message: PHQueue.hostOf(item.url) + " is showing a check. Handle it in the open tab, then press Start again." });
        return;   // the tab stays open for the person; nothing is retried or bypassed
      }
      if (page) {
        try {
          const res = await relay("/api/v1/extension/ingest", "POST", { url: page.url || item.url, title: page.title || "", html: page.html });
          if (res.ok && res.data && res.data.success) ingested++; else unreadable++;
        } catch (e) { unreadable++; }
      } else {
        unreadable++;
      }
      chrome.tabs.remove(tab.id, () => void chrome.runtime.lastError);
      await setQueueState({ ingested, unreadable });
    }
    await setQueueState({ running: false, finishedAt: Date.now(), message: queueStop ? "Stopped." : "Done: " + ingested + " read, " + unreadable + " could not be read." });
  } finally {
    queueRunning = false;
  }
}

async function startQueue() {
  if (queueRunning) return { ok: false, error: "Already running." };
  try {
    const due = await relay("/api/v1/extension/due", "GET", null, { limit: PHQueue.MAX_PAGES_PER_RUN });
    if (!due.ok || !Array.isArray(due.data)) return { ok: false, error: "Could not reach PriceHound at " + BACKEND_URL + " (status " + due.status + ")." };
    if (due.data.length === 0) {
      await setQueueState({ running: false, finishedAt: Date.now(), message: "Nothing is due: every tracked product was read recently." });
      return { ok: true, count: 0 };
    }
    runQueue(due.data);   // runs in the background; the popup reads progress from storage
    return { ok: true, count: due.data.length };
  } catch (e) {
    return { ok: false, error: String(e && e.message ? e.message : e) };
  }
}

// Optional: refresh automatically every 6 hours while the browser is open (off unless the person switches it on in the popup).
async function syncAutoAlarm() {
  const enabled = !!(await chrome.storage.local.get("ph_auto_queue")).ph_auto_queue;
  if (enabled) chrome.alarms.create("ph-queue", { delayInMinutes: 5, periodInMinutes: PHQueue.AUTO_EVERY_MINUTES });
  else chrome.alarms.clear("ph-queue");
}
chrome.runtime.onInstalled.addListener(syncAutoAlarm);
chrome.runtime.onStartup.addListener(syncAutoAlarm);
chrome.storage.onChanged.addListener((changes) => { if (changes.ph_auto_queue) syncAutoAlarm(); });
chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "ph-queue") return;
  const stored = await chrome.storage.local.get(["ph_auto_queue", "ph_queue"]);
  if (PHQueue.shouldAutoRun(!!stored.ph_auto_queue, stored.ph_queue, Date.now())) await startQueue();
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!sender || sender.id !== chrome.runtime.id || !message || !String(message.type || "").startsWith("PH_QUEUE_")) return false;
  (async () => {
    if (message.type === "PH_QUEUE_STOP") {
      queueStop = true;
      sendResponse({ ok: true });
    } else if (message.type === "PH_QUEUE_START") {
      sendResponse(await startQueue());
    }
  })();
  return true;
});
