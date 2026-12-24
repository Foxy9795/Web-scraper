// PriceHound — Background Service Worker
//
// Content scripts run under the *retailer page's* origin, so a direct fetch() to the local PriceHound
// backend is subject to CORS (and the backend only allows its own dashboard origins). The service worker
// is not, because manifest.json grants it host permission for the backend. All backend traffic from page
// context therefore goes through this worker.

// The backend address is a popup setting (ph_backend_url); the default is the owner's app backend on port 8010. Only loopback http is ever accepted.
// Only these backend paths may be reached through the relay, so a compromised page cannot turn the
// extension into a general-purpose local-network proxy.
const ALLOWED_PATHS = new Set(["/api/v1/extension/quick-price", "/api/v1/extension/ingest", "/api/v1/extension/due", "/api/v1/extension/coverage-queue"]);
importScripts("queue_logic.js");

async function getBackendUrl() {
  try {
    const stored = await chrome.storage.local.get("ph_backend_url");
    return PHQueue.normalizeBackendUrl(stored && stored.ph_backend_url) || PHQueue.DEFAULT_BACKEND_URL;
  } catch (e) {
    return PHQueue.DEFAULT_BACKEND_URL;
  }
}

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
      const backendUrl = await getBackendUrl();
      const target = new URL(message.path, backendUrl);
      if (target.origin !== backendUrl || !ALLOWED_PATHS.has(target.pathname)) {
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


// ── Reading pages in this browser (the owner's list of failing stores, and tracked products the server could not refresh) ──────────────────────
// For stores that refuse the PriceHound server. The user starts it from the popup; pages open one at a time in the user's own browser
// (their normal session), the rendered page goes to the local PriceHound through the same ingest as everything else, and the tab closes.
// A store that shows a check (CAPTCHA, "verify you are human") is left open for the person: nothing here solves or hides it.
//
// A Manifest V3 service worker can be stopped by the browser at any time, so the run does not live only in memory:
//   * its progress (items, position, counts, waiting tabs) is saved after every step with a heartbeat time;
//   * when the worker starts again (or the 1-minute watchdog alarm fires) and a run is marked running without a live heartbeat, it resumes from the saved position;
//   * every step has a time limit, so one page or one slow answer can never freeze the run;
//   * Stop is stored too (stopRequested): it works whether the run is alive, restarting or dead, and Reset clears a stuck state.

let queueStop = false;
let queueRunning = false;
const HEARTBEAT_STALE_MS = PHQueue.HEARTBEAT_STALE_MS;
const READ_TIMEOUT_MS = 15000;
const INGEST_TIMEOUT_MS = 60000;
const TAB_LOAD_TIMEOUT_MS = 45000;
const WATCHDOG_ALARM = "ph-queue-watchdog";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function getQueue() {
  return (await chrome.storage.local.get("ph_queue")).ph_queue || {};
}

async function setQueueState(patch) {
  const current = await getQueue();
  const next = Object.assign({}, current, patch, { heartbeat: Date.now() });
  await chrome.storage.local.set({ ph_queue: next });
  return next;
}

async function stopWanted() {
  return queueStop || !!(await getQueue()).stopRequested;
}

function withTimeout(promise, ms, fallback) {
  let timer;
  return Promise.race([promise, new Promise((resolve) => { timer = setTimeout(() => resolve(fallback), ms); })]).finally(() => clearTimeout(timer));
}

const closeTab = (id) => { if (id != null) chrome.tabs.remove(id, () => void chrome.runtime.lastError); };

async function relay(path, method, body, query, timeoutMs) {
  const backendUrl = await getBackendUrl();
  const target = new URL(path, backendUrl);
  if (target.origin !== backendUrl || !ALLOWED_PATHS.has(target.pathname)) return { ok: false, status: 0, data: null };
  if (query) Object.entries(query).forEach(([k, v]) => target.searchParams.set(k, String(v)));
  const headers = { "Content-Type": "application/json" };
  const apiKey = await getApiKey();
  if (apiKey) headers["X-API-Key"] = apiKey;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs || 30000);
  try {
    const resp = await fetch(target.toString(), { method, headers, body: method === "POST" ? JSON.stringify(body || {}) : undefined, signal: ctl.signal });
    let data = null;
    try { data = await resp.json(); } catch (e) { data = null; }
    return { ok: resp.ok, status: resp.status, data };
  } finally {
    clearTimeout(timer);
  }
}

// Pause in short slices: each slice checks for Stop and refreshes the heartbeat (the storage call also keeps the worker awake).
async function patientSleep(ms) {
  let left = ms;
  while (left > 0) {
    if (await stopWanted()) return;
    const slice = Math.min(left, 2000);
    await sleep(slice);
    left -= slice;
    await setQueueState({});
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

function urlWithCurrencyHint(url) {
  try {
    const u = new URL(url);
    const host = u.hostname.toLowerCase();
    if (host.includes("amazon.co.uk") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "GBP");
    } else if ((host.includes("amazon.de") || host.includes("amazon.it") || host.includes("amazon.fr") || host.includes("amazon.es") || host.includes("amazon.nl")) && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "EUR");
    } else if (host.includes("amazon.com.au") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "AUD");
    } else if (host.includes("amazon.com.br") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "BRL");
    } else if (host.includes("amazon.ca") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "CAD");
    } else if (host.includes("amazon.co.jp") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "JPY");
    } else if (host.includes("amazon.in") && !u.searchParams.has("currency")) {
      u.searchParams.set("currency", "INR");
    }
    return u.toString();
  } catch {
    return url;
  }
}

function readTab(tabId, item) {
  const ask = new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, { action: "getPageData", titleHint: item && item.product_title ? item.product_title : undefined, listingId: item && item.listing_id ? item.listing_id : undefined }, (response) => {
      resolve(chrome.runtime.lastError || !response || !response.html ? null : response);
    });
  });
  return withTimeout(ask, READ_TIMEOUT_MS, null);   // a page whose script never answers must not hold the run
}

// Per-URL outcome of the current run, kept in ph_queue.results (url -> {reason, host}) and shown in the popup.
async function recordResult(url, reason) {
  const current = await getQueue();
  const results = Object.assign({}, current.results || {});
  results[url] = { reason, host: PHQueue.hostOf(url), at: Date.now() };
  await setQueueState({ results });
}

async function ingestTab(page, item) {
  try {
    const res = await relay("/api/v1/extension/ingest", "POST", { url: page.url || item.url, title: page.title || "", html: page.html, selected_options: page.selected_options, size_options: page.size_options, other_offers: page.other_offers, listing_id: item.listing_id || page.listing_id || undefined }, null, INGEST_TIMEOUT_MS);
    return PHQueue.reasonFromIngest(res);
  } catch (e) {
    return "unreachable";
  }
}

// Tabs left open for the person because the store showed a check. Nothing here clicks or solves anything: once the PERSON has cleared the check
// and the page no longer looks like one, the page is sent like any other; a tab the person closed is dropped.
async function recheckWaiting(waiting, counts) {
  for (const w of waiting.slice()) {
    let tabExists = true;
    await new Promise((resolve) => chrome.tabs.get(w.tabId, () => { if (chrome.runtime.lastError) tabExists = false; resolve(); }));
    if (!tabExists) { waiting.splice(waiting.indexOf(w), 1); continue; }
    const page = await readTab(w.tabId);
    if (PHQueue.decideRead(page) !== "send") continue;   // still showing the check (or not readable yet)
    const reason = await ingestTab(page, w.item);
    await recordResult(w.item.url, reason);
    if (reason === "ingested") counts.ingested++; else counts.unreadable++;
    closeTab(w.tabId);
    waiting.splice(waiting.indexOf(w), 1);
  }
}

const WAIT_FOR_PERSON_MS = 10 * 60 * 1000;

async function finalizeQueue(message) {
  chrome.alarms.clear(WATCHDOG_ALARM);
  const q = await getQueue();
  if (q.job && q.job.currentTabId != null) closeTab(q.job.currentTabId);
  const waiting = (q.job && q.job.waiting) || [];
  // The last run is remembered for the popup and the dashboard (ph_last_run); a finish with no run behind it (nothing due) is not a run.
  if (q.job) await chrome.storage.local.set({ ph_last_run: PHQueue.summarizeLastRun(q.job, q.results, Date.now()) });
  await setQueueState({
    running: false, finishedAt: Date.now(), job: null, stopRequested: false, message,
    needsYou: waiting.length ? { url: waiting[0].item.url, host: PHQueue.hostOf(waiting[0].item.url) } : null,
  });
}

// `resume` is a saved job when the run is being picked up again after the worker was stopped. `trigger` is "auto" (the timer) or "manual" (the popup).
async function runQueue(items, resume, trigger) {
  if (queueRunning) return;
  queueRunning = true;
  queueStop = false;
  const job = resume || { items, index: 0, lastOpened: {}, walledHosts: [], waiting: [], counts: { ingested: 0, unreadable: 0 }, currentTabId: null, trigger: trigger === "auto" ? "auto" : "manual", startedAt: Date.now() };
  const walledHosts = new Set(job.walledHosts || []);
  const waiting = job.waiting || [];
  const counts = job.counts || { ingested: 0, unreadable: 0 };
  const lastOpened = job.lastOpened || {};
  const save = (patch) => setQueueState(Object.assign({ job: { items: job.items, index: job.index, lastOpened, walledHosts: [...walledHosts], waiting, counts, currentTabId: job.currentTabId, trigger: job.trigger, startedAt: job.startedAt } }, patch));
  chrome.alarms.create(WATCHDOG_ALARM, { periodInMinutes: 1 });
  try {
    if (resume) {
      closeTab(job.currentTabId);   // the page that was being read when the worker stopped is read again
      job.currentTabId = null;
      await save({ running: true, stopRequested: false, message: "Carrying on (the browser had paused the extension)." });
    } else {
      await save({ running: true, stopRequested: false, needsYou: null, results: {}, total: items.length, index: 0, ingested: 0, unreadable: 0, message: "Starting..." });
    }
    for (; job.index < job.items.length && !(await stopWanted()); job.index++) {
      const item = job.items[job.index];
      const host = PHQueue.hostOf(item.url);
      try {
        if (!PHQueue.isOpenable(item.url)) { counts.unreadable++; await recordResult(item.url, "not_openable"); await save(Object.assign({ index: job.index + 1 }, counts)); continue; }
        if (walledHosts.has(host)) { counts.unreadable++; await recordResult(item.url, "challenge_skipped"); await save(Object.assign({ index: job.index + 1 }, counts)); continue; }
        await save({ index: job.index + 1, message: "Waiting before " + host });
        await patientSleep(PHQueue.waitBefore(item.url, lastOpened, Date.now()));
        if (await stopWanted()) break;
        lastOpened[host] = Date.now();
        await save({ message: "Reading " + host });
        const tab = await chrome.tabs.create({ url: urlWithCurrencyHint(item.url), active: false });
        job.currentTabId = tab.id;
        await save({});
        const loaded = await waitForTabComplete(tab.id, TAB_LOAD_TIMEOUT_MS);
        let finalUrl = await new Promise((resolve) => chrome.tabs.get(tab.id, (t) => resolve(chrome.runtime.lastError || !t ? "" : t.url || "")));
        if (loaded && !finalUrl) {
          try {
            const res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => window.location.href });
            finalUrl = (res && res[0] && res[0].result) || "";
          } catch (e) { /* scripting may be denied on non-matching host */ }
        }
        if (loaded && finalUrl && PHQueue.redirectedAway(item.url, finalUrl)) {
          counts.unreadable++;
          await recordResult(item.url, "moved");
          closeTab(tab.id);
          job.currentTabId = null;
          await save(counts);
          continue;
        }
        if (loaded) await patientSleep(5000);   // let the page's own scripts fill in the price
        let page = loaded && !(await stopWanted()) ? await readTab(tab.id, item) : null;
        if (page && page.url && PHQueue.redirectedAway(item.url, page.url)) {
          counts.unreadable++;
          await recordResult(item.url, "moved");
          closeTab(tab.id);
          job.currentTabId = null;
          await save(counts);
          continue;
        }
        if (page && page.follow_url && PHQueue.hostOf(page.follow_url) === host) {
          // the tracked address is a category page: open the card that is this product (same store only) and read that page instead
          await chrome.tabs.update(tab.id, { url: page.follow_url });
          if (await waitForTabComplete(tab.id, TAB_LOAD_TIMEOUT_MS)) { await patientSleep(5000); page = await readTab(tab.id, null); } else page = null;
        }
        let verdict = PHQueue.decideRead(page);
        if (verdict === "challenge") {
          // A store's "just a moment" check usually clears by itself in a real browser session (what a patient human sees): wait and read again for up to ~30 s
          // before treating the store as walled. Nothing is clicked or solved here.
          for (let waited = 0; waited < 30000 && verdict === "challenge" && !(await stopWanted()); waited += 3000) {
            await patientSleep(3000);
            page = (await readTab(tab.id, null)) || page;
            verdict = PHQueue.decideRead(page);
          }
        }
        if (verdict === "challenge") {
          // Leave this tab open and in front for the person, skip the rest of this store, and carry on with the other stores.
          walledHosts.add(host);
          waiting.push({ tabId: tab.id, item });
          job.currentTabId = null;
          await chrome.tabs.update(tab.id, { active: true });
          await recordResult(item.url, "challenge");
          counts.unreadable++;
          await save(Object.assign({ needsYou: { url: item.url, host }, message: host + " is showing a check. Handle it in the open tab; the other stores continue." }, counts));
          continue;
        }
        const reason = verdict === "send" ? await ingestTab(page, item) : "unreachable";
        if (reason === "banned") walledHosts.add(host);      // the store blocked this address: no further page of it is opened in this run
        if (reason === "ingested") counts.ingested++; else counts.unreadable++;
        await recordResult(item.url, reason);
        closeTab(tab.id);
        job.currentTabId = null;
        await recheckWaiting(waiting, counts);
        await save(counts);
      } catch (e) {
        // one broken page never ends the run
        counts.unreadable++;
        await recordResult(item.url, "unreachable");
        closeTab(job.currentTabId);
        job.currentTabId = null;
        await save(counts);
      }
    }
    // Stores that showed a check: give the person a while to clear it, then read those tabs. Nothing is retried on their behalf.
    const waitStart = Date.now();
    while (waiting.length && !(await stopWanted()) && Date.now() - waitStart < WAIT_FOR_PERSON_MS) {
      await save(Object.assign({ message: "Waiting for you to clear the check in " + waiting.length + " open tab(s)." }, counts));
      await patientSleep(8000);
      await recheckWaiting(waiting, counts);
    }
    const stopped = await stopWanted();
    await save(counts);
    await finalizeQueue(stopped ? "Stopped." : "Done: " + counts.ingested + " read, " + counts.unreadable + " could not be read." + (waiting.length ? " " + waiting.length + " tab(s) still show a check." : ""));
  } finally {
    queueRunning = false;
  }
}

// Called whenever the worker starts, from the watchdog alarm and from the popup: a run marked running whose heartbeat has stopped is picked up
// again from its saved position (or closed if Stop was asked for).
async function recoverQueue(force) {
  if (queueRunning) return { ok: true, state: "alive" };
  const q = await getQueue();
  if (!q.running) return { ok: true, state: "idle" };
  const stale = Date.now() - (q.heartbeat || 0) > HEARTBEAT_STALE_MS;
  if (!stale && !force) return { ok: true, state: "starting" };
  const job = q.job;
  if (q.stopRequested || !job || !Array.isArray(job.items) || job.index >= job.items.length) {
    await finalizeQueue(q.stopRequested ? "Stopped." : "Finished.");
    return { ok: true, state: "closed" };
  }
  runQueue(null, job);
  return { ok: true, state: "resumed" };
}

// source "due": tracked listings the server could not refresh. source "coverage": product pages of stores the server still fails on (owner's list).
// trigger: "auto" from the timer, "manual" from the popup.
async function startQueue(source, trigger) {
  if (queueRunning) return { ok: false, error: "Already running." };
  const q = await getQueue();
  if (q.running && Date.now() - (q.heartbeat || 0) <= HEARTBEAT_STALE_MS) return { ok: false, error: "Already running." };
  const backendUrl = await getBackendUrl();
  try {
    const coverage = source === "coverage";
    const res = coverage
      ? await relay("/api/v1/extension/coverage-queue", "GET", null, { limit: PHQueue.MAX_PAGES_PER_RUN })
      : await relay("/api/v1/extension/due", "GET", null, { limit: PHQueue.MAX_PAGES_PER_RUN });
    if (!res.ok || !Array.isArray(res.data)) return { ok: false, error: "Could not reach PriceHound at " + backendUrl + " (status " + res.status + "). Check the address in the popup." };
    if (res.data.length === 0) {
      await setQueueState({ running: false, finishedAt: Date.now(), job: null, message: coverage ? "No pinned product pages to open." : "Nothing is due: every tracked product was read recently." });
      return { ok: true, count: 0 };
    }
    const items = coverage ? PHQueue.interleaveByHost(res.data) : res.data;
    runQueue(items, null, trigger);   // runs in the background; the popup reads progress from storage
    return { ok: true, count: items.length };
  } catch (e) {
    return { ok: false, error: String(e && e.message ? e.message : e) };
  }
}

// Refresh automatically every 2 hours while the browser is open (on by default; the person can switch it off in the popup).
async function syncAutoAlarm() {
  const enabled = (await chrome.storage.local.get("ph_auto_queue")).ph_auto_queue !== false;      // on unless the person switched it off
  if (enabled) chrome.alarms.create("ph-queue", { delayInMinutes: 5, periodInMinutes: PHQueue.AUTO_EVERY_MINUTES });
  else chrome.alarms.clear("ph-queue");
}
chrome.runtime.onInstalled.addListener(syncAutoAlarm);
chrome.runtime.onStartup.addListener(syncAutoAlarm);
chrome.storage.onChanged.addListener((changes) => { if (changes.ph_auto_queue) syncAutoAlarm(); });
chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === WATCHDOG_ALARM) { await recoverQueue(false); return; }
  if (alarm.name !== "ph-queue") return;
  const stored = await chrome.storage.local.get(["ph_auto_queue", "ph_queue"]);
  if (PHQueue.shouldAutoRun(stored.ph_auto_queue !== false, stored.ph_queue, Date.now())) await startQueue(undefined, "auto");
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!sender || sender.id !== chrome.runtime.id || !message || !String(message.type || "").startsWith("PH_QUEUE_")) return false;
  (async () => {
    if (message.type === "PH_QUEUE_STOP") {
      queueStop = true;
      await setQueueState({ stopRequested: true });
      if (!queueRunning) await finalizeQueue("Stopped.");   // nothing alive to notice the request: close the run right now
      sendResponse({ ok: true });
    } else if (message.type === "PH_QUEUE_RESET") {
      queueStop = true;
      await finalizeQueue("Reset. Press Start to begin again.");
      sendResponse({ ok: true });
    } else if (message.type === "PH_QUEUE_RECOVER") {
      sendResponse(await recoverQueue(false));
    } else if (message.type === "PH_QUEUE_START") {
      sendResponse(await startQueue(message.source, "manual"));
    } else if (message.type === "PH_QUEUE_STATUS") {
      // Read by the dashboard bridge: when the next automatic run is due. Values only (the timer is read here, content scripts cannot).
      const stored = await chrome.storage.local.get("ph_auto_queue");
      const on = stored.ph_auto_queue !== false;
      const alarm = on ? await new Promise((resolve) => chrome.alarms.get("ph-queue", (a) => resolve(a || null))) : null;
      sendResponse({
        autoEveryMinutes: on ? PHQueue.AUTO_EVERY_MINUTES : null,
        nextAutoRunAt: alarm && alarm.scheduledTime ? new Date(alarm.scheduledTime).toISOString() : null,
      });
    }
  })();
  return true;
});

// A fresh worker has no run in memory: if the saved state says a run was going, carry on from where it stopped.
recoverQueue(true);
