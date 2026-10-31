// Runs extension/background.js for real inside Node with a minimal simulated browser (chrome.storage / tabs / alarms / runtime, fetch).
// The reading queue must: finish a normal run, stop when asked (also when its worker was paused by the browser), resume from its saved position
// after a restart, and never hang on a page that does not answer.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const EXT = path.join(__dirname, "..");
const SOURCE = fs.readFileSync(path.join(EXT, "background.js"), "utf8");
const LOGIC = fs.readFileSync(path.join(EXT, "queue_logic.js"), "utf8");

const PRODUCT = "<html><body><h1>Widget</h1><p>$49.99</p><button>Add to cart</button></body></html>";

function makeWorld({ redirects = {}, storage = {}, queueItems = [], pageFor = () => PRODUCT, hangReadFor = () => false, ingestOk = true, alarmAt = null } = {}) {
  const calls = { tabsCreated: [], tabsRemoved: [], ingested: [], alarmsCreated: [], alarmsCleared: [] };
  let nextTab = 1;
  const listeners = { message: null, alarm: null };
  const store = storage;
  const chrome = {
    runtime: {
      id: "x",
      onMessage: { addListener(fn) { listeners.message = fn; } },
      onInstalled: { addListener() {} },
      onStartup: { addListener() {} },
      lastError: null,
    },
    storage: {
      local: {
        get(keys, cb) {
          const list = Array.isArray(keys) ? keys : [keys];
          const out = {};
          for (const k of list) if (k in store) out[k] = JSON.parse(JSON.stringify(store[k]));
          if (cb) { cb(out); return undefined; }
          return Promise.resolve(out);
        },
        set(obj, cb) {
          for (const [k, v] of Object.entries(obj)) store[k] = JSON.parse(JSON.stringify(v));
          if (cb) cb();
          return Promise.resolve();
        },
      },
      onChanged: { addListener() {} },
    },
    alarms: {
      create(name) { calls.alarmsCreated.push(name); },
      clear(name) { calls.alarmsCleared.push(name); },
      get(name, cb) { cb(alarmAt ? { name, scheduledTime: alarmAt } : undefined); },
      onAlarm: { addListener(fn) { listeners.alarm = fn; } },
    },
    tabs: {
      create(opts) { const id = nextTab++; calls.tabsCreated.push({ id, url: opts.url }); return Promise.resolve({ id }); },
      get(id, cb) {
        const created = calls.tabsCreated.find((t) => t.id === id);
        const url = created ? (redirects[created.url] || created.url) : "";
        cb({ id, status: "complete", url });
      },
      update() { return Promise.resolve(); },
      remove(id, cb) { calls.tabsRemoved.push(id); if (cb) cb(); },
      onUpdated: { addListener() {}, removeListener() {} },
      sendMessage(id, msg, cb) {
        const url = (calls.tabsCreated.find((t) => t.id === id) || {}).url || "";
        if (hangReadFor(url)) return;       // a page whose script never answers
        cb({ url, title: "t", html: pageFor(url) });
      },
    },
  };
  const fetch = async (target, init) => {
    const u = String(target);
    if (u.includes("/coverage-queue") || u.includes("/extension/due")) return { ok: true, status: 200, json: async () => queueItems };
    if (u.includes("/extension/ingest")) { calls.ingested.push(JSON.parse(init.body).url); return { ok: ingestOk, status: 200, json: async () => ({ success: ingestOk }) }; }
    return { ok: false, status: 404, json: async () => null };
  };
  const sandbox = { chrome, fetch, console, URL, AbortController, Promise, JSON, Date, Math, Object, Number, String, Array, Set, Map, setTimeout: (fn) => { setImmediate(fn); return 1; }, clearTimeout: () => {} };
  sandbox.self = sandbox;
  sandbox.importScripts = () => vm.runInContext(LOGIC, sandbox);
  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);
  const send = (message) => new Promise((resolve) => { listeners.message(message, { id: "x" }, resolve); });
  return { store, calls, send, listeners };
}

const tick = () => new Promise((r) => setImmediate(r));
async function until(fn, label) {
  for (let i = 0; i < 4000; i++) { if (await fn()) return; await tick(); }
  assert.fail("timed out waiting for: " + label);
}
const items = (n) => Array.from({ length: n }, (_, i) => ({ domain: `s${i}.com`, name: `S${i}`, url: `https://www.s${i}.com/p/widget-${i}` }));

test("a normal run reads every page, ingests it and closes each tab", async () => {
  const w = makeWorld({ queueItems: items(3) });
  const res = await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  assert.deepStrictEqual([res.ok, res.count], [true, 3]);
  await until(() => w.store.ph_queue && (w.store.ph_queue || {}).running === false && (w.store.ph_queue || {}).finishedAt, "run finished");
  assert.strictEqual(w.calls.ingested.length, 3);
  assert.deepStrictEqual(w.calls.tabsRemoved.sort(), [1, 2, 3]);
  assert.match(w.store.ph_queue.message, /Done: 3 read/);
  assert.strictEqual(w.store.ph_queue.job, null);
  assert.ok(w.calls.alarmsCleared.includes("ph-queue-watchdog"));
});

test("Stop ends a run that is in progress", async () => {
  const w = makeWorld({ queueItems: items(30) });
  await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  await until(() => w.calls.ingested.length >= 2, "two pages read");
  await w.send({ type: "PH_QUEUE_STOP" });
  await until(() => (w.store.ph_queue || {}).running === false, "run closed");
  assert.strictEqual(w.store.ph_queue.message, "Stopped.");
  assert.ok(w.calls.ingested.length < 30);
});

test("Stop works when nothing is alive: a run marked running by a worker the browser had paused is closed at once", async () => {
  const old = Date.now() - 10 * 60 * 1000;
  // stopRequested already saved: a fresh worker closes the run instead of resuming it
  const w = makeWorld({ storage: { ph_queue: { running: true, heartbeat: old, stopRequested: true, message: "Reading canadiantire.ca", job: { items: items(5), index: 2, lastOpened: {}, walledHosts: [], waiting: [], counts: { ingested: 1, unreadable: 0 }, currentTabId: 9 } } } });
  await until(() => (w.store.ph_queue || {}).running === false, "closed");
  assert.strictEqual(w.store.ph_queue.message, "Stopped.");
  assert.ok(w.calls.tabsRemoved.includes(9), "the page that was being read is closed");
  assert.strictEqual(w.calls.ingested.length, 0);
});

test("a stuck run (stale heartbeat, no Stop) is picked up again from its saved position", async () => {
  const old = Date.now() - 10 * 60 * 1000;
  const list = items(5);
  const w = makeWorld({ storage: { ph_queue: { running: true, heartbeat: old, total: 5, index: 3, message: "Reading s2.com", ingested: 2, unreadable: 0, results: {}, job: { items: list, index: 2, lastOpened: {}, walledHosts: [], waiting: [], counts: { ingested: 2, unreadable: 0 }, currentTabId: null } } } });
  await until(() => (w.store.ph_queue || {}).running === false, "run finished after resuming");
  assert.deepStrictEqual(w.calls.ingested, [list[2].url, list[3].url, list[4].url]);   // pages 0 and 1 were already done
  assert.match(w.store.ph_queue.message, /Done: 5 read/);
});

test("Reset clears a stuck state even when no run can be resumed", async () => {
  const w = makeWorld({ storage: { ph_queue: { running: true, heartbeat: Date.now(), message: "Reading x", job: null } } });
  await tick();
  const res = await w.send({ type: "PH_QUEUE_RESET" });
  assert.strictEqual(res.ok, true);
  await until(() => (w.store.ph_queue || {}).running === false, "reset");
  assert.match(w.store.ph_queue.message, /Reset/);
});

test("a page that never answers does not freeze the run: it is recorded as unreachable and the next page is read", async () => {
  const list = items(3);
  const w = makeWorld({ queueItems: list, hangReadFor: (url) => url === list[1].url });
  await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  await until(() => (w.store.ph_queue || {}).running === false && (w.store.ph_queue || {}).finishedAt, "run finished");
  assert.strictEqual(w.calls.ingested.length, 2);
  assert.strictEqual(w.store.ph_queue.results[list[1].url].reason, "unreachable");
});

test("a store that shows a check is left open for the person and the other stores carry on", async () => {
  const list = items(3);
  const w = makeWorld({ queueItems: list, pageFor: (url) => (url === list[0].url ? "<html><title>Just a moment...</title></html>" : PRODUCT) });
  await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  await until(() => w.calls.ingested.length === 2, "the two normal pages were read");
  assert.ok(!w.calls.tabsRemoved.includes(1), "the tab that shows the check stays open");
  assert.strictEqual(w.store.ph_queue.results[list[0].url].reason, "challenge");
  await w.send({ type: "PH_QUEUE_STOP" });
  await until(() => (w.store.ph_queue || {}).running === false, "closed");
});

test("a second Start is refused while a live run exists", async () => {
  const w = makeWorld({ queueItems: items(30) });
  assert.strictEqual((await w.send({ type: "PH_QUEUE_START", source: "coverage" })).ok, true);
  await until(() => w.calls.ingested.length >= 1, "first page read");
  assert.strictEqual((await w.send({ type: "PH_QUEUE_START", source: "coverage" })).ok, false);
  await w.send({ type: "PH_QUEUE_STOP" });
  await until(() => (w.store.ph_queue || {}).running === false, "closed");
});

test("a page that redirects to the store's home page is recorded as moved and is not read", async () => {
  const list = items(3);
  const w = makeWorld({ queueItems: list, redirects: { [list[1].url]: "https://www.s1.com/" } });
  await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  await until(() => (w.store.ph_queue || {}).running === false && (w.store.ph_queue || {}).finishedAt, "run finished");
  assert.strictEqual(w.store.ph_queue.results[list[1].url].reason, "moved");
  assert.strictEqual(w.calls.ingested.length, 2);
});

// ── the last run (ph_last_run) and the status the dashboard asks for ────────────────────────────────────────────────
test("a manual run leaves its summary in ph_last_run: who started it, when, how many read and failed; no URLs", async () => {
  const w = makeWorld({ queueItems: items(3) });
  await w.send({ type: "PH_QUEUE_START", source: "coverage" });
  await until(() => w.store.ph_last_run, "last run saved");
  const run = w.store.ph_last_run;
  assert.strictEqual(run.source, "manual");
  assert.deepStrictEqual([run.total, run.rowsRead, run.rowsFailed, run.failures], [3, 3, 0, []]);
  assert.ok(!Number.isNaN(Date.parse(run.startedAt)) && !Number.isNaN(Date.parse(run.finishedAt)), JSON.stringify(run));
  assert.ok(Date.parse(run.startedAt) <= Date.parse(run.finishedAt));
  assert.ok(!JSON.stringify(run).includes("https://"), "no URL in the summary");
  assert.match(w.store.ph_queue.message, /Done: 3 read/, "the existing run record is unchanged");
});

test("an automatic run is labelled auto, and failures are listed by host and short reason (at most five)", async () => {
  const w = makeWorld({ queueItems: items(7), ingestOk: false, storage: { ph_auto_queue: true } });
  await w.listeners.alarm({ name: "ph-queue" });
  await until(() => w.store.ph_last_run, "auto run saved");
  const run = w.store.ph_last_run;
  assert.strictEqual(run.source, "auto");
  assert.deepStrictEqual([run.total, run.rowsRead, run.rowsFailed], [7, 0, 7]);
  assert.strictEqual(run.failures.length, 5, "capped at five");
  for (const f of run.failures) {
    assert.match(f.host, /^s\d+\.com$/);
    assert.strictEqual(f.reason, "could not be loaded or read");
  }
  assert.ok(!JSON.stringify(run).includes("?") && !JSON.stringify(run).includes("https://"));
});

test("a run that is stopped is still remembered, and a paused run keeps its start time and origin when it is picked up again", async () => {
  const w = makeWorld({ queueItems: items(2), storage: { ph_queue: { running: true, heartbeat: 1, job: { items: items(2), index: 1, lastOpened: {}, walledHosts: [], waiting: [], counts: { ingested: 1, unreadable: 0 }, currentTabId: null, trigger: "auto", startedAt: 1_700_000_000_000 } } } });
  await w.send({ type: "PH_QUEUE_RECOVER" });
  await until(() => w.store.ph_last_run, "resumed run saved");
  assert.strictEqual(w.store.ph_last_run.source, "auto");
  assert.strictEqual(w.store.ph_last_run.startedAt, new Date(1_700_000_000_000).toISOString());
});

test("PH_QUEUE_STATUS answers with the next automatic run from the alarm, or nulls when automatic refresh is off", async () => {
  const on = makeWorld({ alarmAt: 1_700_000_600_000, storage: { ph_auto_queue: true } });
  // replies are built inside the vm sandbox (another realm), so compare plain copies
  const plain = (o) => JSON.parse(JSON.stringify(o));
  const a = await on.send({ type: "PH_QUEUE_STATUS" });
  assert.deepStrictEqual(plain(a), { autoEveryMinutes: 120, nextAutoRunAt: new Date(1_700_000_600_000).toISOString() });
  const off = makeWorld({ alarmAt: 1_700_000_600_000, storage: { ph_auto_queue: false } });
  assert.deepStrictEqual(plain(await off.send({ type: "PH_QUEUE_STATUS" })), { autoEveryMinutes: null, nextAutoRunAt: null });
  const none = makeWorld({ storage: { ph_auto_queue: true } });
  assert.deepStrictEqual(plain(await none.send({ type: "PH_QUEUE_STATUS" })), { autoEveryMinutes: 120, nextAutoRunAt: null });
});
