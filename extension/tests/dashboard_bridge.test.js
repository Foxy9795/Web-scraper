// Runs extension/dashboard_bridge.js for real inside Node: a simulated dashboard window and the chrome.* calls the bridge makes.
// The status reply must carry values only, and only for messages from the page's own origin.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "dashboard_bridge.js"), "utf8");
const ORIGIN = "http://localhost:3010";

// `worker` answers PH_QUEUE_STATUS (or fails with lastError when it is null, as when no service worker answers).
function makeBridge({ storage = {}, worker = { autoEveryMinutes: 120, nextAutoRunAt: "2026-10-28T12:00:00.000Z" } } = {}) {
  const listeners = [];
  const posted = [];
  const sent = [];
  const window = {
    location: { origin: ORIGIN },
    addEventListener(type, fn) { if (type === "message") listeners.push(fn); },
    postMessage(data, origin) { posted.push({ data, origin }); },
  };
  window.window = window;
  const chrome = {
    runtime: {
      lastError: null,
      sendMessage(msg, cb) {
        sent.push(msg);
        if (worker === null) { chrome.runtime.lastError = { message: "no receiver" }; cb(undefined); chrome.runtime.lastError = null; }
        else cb(worker);
      },
    },
    storage: {
      local: {
        get(keys, cb) { const out = {}; for (const k of keys) if (k in storage) out[k] = storage[k]; cb(out); },
        set(obj, cb) { Object.assign(storage, obj); if (cb) cb(); },
      },
    },
  };
  const sandbox = { window, chrome, console, Date, Number, Object, Array, String, Math, JSON, Promise };
  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);
  const fire = (event) => listeners.forEach((fn) => fn(event));
  return { fire, posted, sent, window };
}
const fromPage = (data, extra = {}) => ({ source: null, origin: ORIGIN, data, ...extra });

test("the page's status request gets the saved last run and the schedule, as values only", () => {
  const storage = {
    ph_last_run: {
      source: "auto", startedAt: "2026-10-28T09:50:00.000Z", finishedAt: "2026-10-28T10:00:00.000Z",
      total: 8, rowsRead: 5, rowsFailed: 3,
      failures: [{ host: "b.com", reason: "shows a check" }, { host: "c.com", reason: "page read, no price found" }],
      results: { "https://secret.example/p?x=1": { reason: "ingested" } },   // must never leave the bridge
      extraField: "https://leak.example",
    },
  };
  const b = makeBridge({ storage });
  b.fire(Object.assign(fromPage({ type: "PRICEHOUND_STATUS_REQUEST" }), { source: b.window }));
  assert.equal(b.sent.length, 1);
  assert.deepEqual(b.sent[0], { type: "PH_QUEUE_STATUS" });
  assert.equal(b.posted.length, 1);
  const reply = JSON.parse(JSON.stringify(b.posted[0]));
  assert.equal(b.posted[0].origin, ORIGIN, "replied to the page's own origin only");
  assert.equal(reply.data.type, "PRICEHOUND_STATUS_REPLY");
  assert.deepEqual(reply.data, {
    type: "PRICEHOUND_STATUS_REPLY",
    lastRun: {
      source: "auto", startedAt: "2026-10-28T09:50:00.000Z", finishedAt: "2026-10-28T10:00:00.000Z",
      total: 8, rowsRead: 5, rowsFailed: 3,
      failures: [{ host: "b.com", reason: "shows a check" }, { host: "c.com", reason: "page read, no price found" }],
    },
    autoEveryMinutes: 120,
    nextAutoRunAt: "2026-10-28T12:00:00.000Z",
  });
  assert.ok(!JSON.stringify(reply.data).includes("http"), "no URL in the reply");
});

test("with no run yet, and with no service worker answering, the reply has nulls, not guesses", () => {
  const b = makeBridge({ worker: null });
  b.fire(Object.assign(fromPage({ type: "PRICEHOUND_STATUS_REQUEST" }), { source: b.window }));
  assert.deepEqual(JSON.parse(JSON.stringify(b.posted[0].data)), { type: "PRICEHOUND_STATUS_REPLY", lastRun: null, autoEveryMinutes: null, nextAutoRunAt: null });
  const c = makeBridge({ worker: { autoEveryMinutes: null, nextAutoRunAt: null } });
  c.fire(Object.assign(fromPage({ type: "PRICEHOUND_STATUS_REQUEST" }), { source: c.window }));
  assert.equal(c.posted[0].data.lastRun, null);
  assert.equal(c.posted[0].data.autoEveryMinutes, null);
});

test("a status request from another origin, or from another window, is ignored", () => {
  const b = makeBridge();
  b.fire({ source: b.window, origin: "https://evil.example", data: { type: "PRICEHOUND_STATUS_REQUEST" } });
  b.fire({ source: {}, origin: ORIGIN, data: { type: "PRICEHOUND_STATUS_REQUEST" } });
  assert.equal(b.sent.length, 0);
  assert.equal(b.posted.length, 0);
});

test("ping still answers with pong, and the open request still acknowledges with its id", () => {
  const b = makeBridge();
  b.fire({ source: b.window, origin: ORIGIN, data: { type: "PRICEHOUND_PING" } });
  assert.equal(b.posted[0].data.type, "PRICEHOUND_PONG");
  assert.ok("version" in b.posted[0].data);      // the version of the extension (null when it cannot be read)
  assert.equal(b.posted[0].origin, ORIGIN);
  b.fire({ source: b.window, origin: ORIGIN, data: { type: "PRICEHOUND_OPEN_REQUEST", listingId: 41 } });
  assert.deepEqual(b.posted[1], { data: { type: "PRICEHOUND_OPEN_ACK", listingId: 41 }, origin: ORIGIN });
});
