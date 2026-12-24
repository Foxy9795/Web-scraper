// Runs extension/content.js for real inside Node with a minimal simulated browser (window, document, chrome.*).
//   node --test extension/tests
// This is NOT a substitute for loading the extension in Chrome (see extension/TESTING.md); it checks the logic a real page would run.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");

function makeEnv({ hostname = "www.bestbuy.com", pathname = "/product/x", quickPrice, ingestOk = true, storage = {}, productMarkup = false, hash = "" }) {
  const sent = [];
  let lookups = 0;
  const nodes = {};
  const body = { children: [], appendChild(el) { this.children.push(el); if (el.id) nodes[el.id] = el; for (const c of el.children || []) if (c.id) nodes[c.id] = c; } };
  const mk = (tag) => ({
    tag, style: {}, children: [], id: "", innerHTML: "", innerText: "", attrs: {}, listeners: {},
    appendChild(el) { this.children.push(el); if (el.id) nodes[el.id] = el; },
    remove() { if (this.id && nodes[this.id] === this) delete nodes[this.id]; },
    addEventListener(evt, fn) { this.listeners[evt] = fn; },
    setAttribute(name, value) { this.attrs[name] = String(value); },
  });
  const document = {
    title: "Test page",
    documentElement: { outerHTML: "<html><body>rendered page</body></html>" },
    // only present when the simulated page carries product markup (JSON-LD Product / og:type product)
    // productMarkup may be a number N: the markup only appears after N lookups (a client-rendered page filling itself in)
    ...(productMarkup ? { querySelector: () => (typeof productMarkup === "number" && ++lookups <= productMarkup ? null : {}), querySelectorAll: () => [] } : {}),
    body,
    createElement: mk,
    getElementById(id) {
      if (nodes[id]) return nodes[id];
      // buttons live inside the card's innerHTML; expose the ones the script wires up
      const root = nodes["pricehound-overlay-root"];
      const card = root && root.children[0] ? root.children[0] : Object.values(nodes).find((n) => typeof n.innerHTML === "string");
      const html = card ? card.innerHTML : "";
      if (id && html.includes(`id="${id}"`)) {
        const el = mk("button");
        el.id = id;
        el.addEventListener = (evt, fn) => { el.listeners[evt] = fn; };
        nodes[id] = el;
        return el;
      }
      return null;
    },
  };
  // overlay root is appended to body; walk its card for innerHTML
  const origAppend = body.appendChild.bind(body);
  body.appendChild = (el) => { origAppend(el); };
  const chrome = {
    runtime: {
      lastError: null,
      onMessage: { addListener() {} },
      sendMessage(msg, cb) {
        sent.push(msg);
        if (msg.path.endsWith("quick-price")) cb({ ok: true, status: 200, data: quickPrice });
        else { const ok = typeof ingestOk === "function" ? ingestOk() : ingestOk; cb({ ok, status: ok ? 200 : 500, data: { success: ok } }); }
      },
    },
    storage: {
      local: {
        get(keys, cb) { const out = {}; for (const k of keys) if (k in storage) out[k] = storage[k]; cb(out); },
        set(obj) { Object.assign(storage, obj); },
      },
    },
  };
  // window.setTimeout is recorded, not run: the read note's 12-second hide is checked by firing it on purpose (see the note tests)
  const timers = [];
  const window = {
    location: { href: `https://${hostname}${pathname}?utm_source=x`, hostname, origin: `https://${hostname}`, pathname, hash },
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); },
  };
  const sandbox = { window, document, chrome, console, setTimeout: (fn) => fn(), Number, String, Date, Intl, Math, encodeURIComponent, isFinite: Number.isFinite, Promise, JSON, Object };
  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);
  const overlayHtml = () => {
    const root = nodes["pricehound-overlay-root"];
    return root && root.children[0] ? root.children[0].innerHTML : "";
  };
  return { sent, storage, overlayHtml, nodes, timers };
}

const tick = () => new Promise((r) => setImmediate(r));

const TRACKED_INR = {
  is_tracked: true, product_id: 7, current_price: 1999, currency: "INR", readings: 2, first_seen_at: null, low_90d: null,
  source_label: "your browser", last_seen_at: new Date(Date.now() - 5 * 60000).toISOString(), needs_browser_refresh: false,
  dashboard_url: "http://localhost:3010/products/7",
};
const CARD_ON = () => ({ ph_page_card: true });
const VERDICT_WORDS = /STEAL|FAIR|Confidence|Cheaper|Scrapes|Radar|1-Click/i;

test("the page note is off by default: a tracked page shows nothing until the popup switch is on", async () => {
  const env = makeEnv({ quickPrice: TRACKED_INR });
  await tick(); await tick();
  assert.strictEqual(env.overlayHtml(), "");
  assert.deepStrictEqual(env.sent.map((m) => m.path), ["/api/v1/extension/quick-price"]);   // the lookup still happens; nothing else is sent
});

test("with the switch on, an INR price is shown as INR with facts only: no verdicts, badges or confidence words", async () => {
  const env = makeEnv({ quickPrice: TRACKED_INR, storage: CARD_ON() });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(html.includes("₹"), html);
  assert.ok(!html.includes("$"), "no dollar sign for an INR listing");
  assert.ok(html.includes("Last read") && html.includes("your browser") && html.includes("2 readings so far"), html);
  assert.ok(!VERDICT_WORDS.test(html), html);
  assert.ok(!html.includes("Lowest in 90 days"), "no 90-day line without real history");
});

test("the 90-day low is shown only when the server sends one, in its own currency", async () => {
  const env = makeEnv({ quickPrice: { ...TRACKED_INR, low_90d: { price: 1799, currency: "INR" } }, storage: CARD_ON() });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(html.includes("Lowest in 90 days") && html.includes("₹"), html);
});

test("an unknown currency shows the bare number, not a currency symbol", async () => {
  const env = makeEnv({ quickPrice: { ...TRACKED_INR, currency: null }, storage: CARD_ON() });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(html.includes("1999.00") && !html.includes("$") && !html.includes("₹"), html);
});

test("hostile backend strings are escaped, and a dashboard link that is not a loopback products address is replaced", async () => {
  const evil = { ...TRACKED_INR, currency: "USD", source_label: "<script>alert(2)</script>", dashboard_url: "https://evil.example/steal?x=<img src=x onerror=alert(1)>" };
  const env = makeEnv({ quickPrice: evil, storage: CARD_ON() });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(!/<script>alert/.test(html) && !/<img src=x/.test(html) && !html.includes("evil.example"), html);
  assert.ok(html.includes("&lt;"), html);
  assert.ok(html.includes('href="http://localhost:3010/products/7"'), html);
});

test("the server's loopback dashboard address is used as given", async () => {
  const env = makeEnv({ quickPrice: { ...TRACKED_INR, dashboard_url: "http://127.0.0.1:3010/products/7" }, storage: CARD_ON() });
  await tick(); await tick();
  assert.ok(env.overlayHtml().includes('href="http://127.0.0.1:3010/products/7"'), env.overlayHtml());
});

test("closing the note hides it on that store for 7 days; other stores are not affected", async () => {
  const storage = CARD_ON();
  const env = makeEnv({ quickPrice: TRACKED_INR, storage });
  await tick(); await tick();
  assert.ok(env.overlayHtml().includes("PriceHound"));
  env.nodes["ph-close-btn"].listeners.click();
  const until = storage.ph_card_hidden["www.bestbuy.com"];
  assert.ok(until > Date.now() + 6 * 24 * 3600 * 1000 && until < Date.now() + 8 * 24 * 3600 * 1000);
  const again = makeEnv({ quickPrice: TRACKED_INR, storage });
  await tick(); await tick();
  assert.strictEqual(again.overlayHtml(), "");
  const other = makeEnv({ hostname: "www.target.com", quickPrice: TRACKED_INR, storage });
  await tick(); await tick();
  assert.ok(other.overlayHtml().includes("PriceHound"));
});

test("an untracked page never shows a note, even with the switch on", async () => {
  const env = makeEnv({ quickPrice: { is_tracked: false, url: "x", message: "not tracked" }, storage: CARD_ON() });
  await tick(); await tick();
  assert.strictEqual(env.overlayHtml(), "");
});

test("a tracked page that needs a browser refresh silently sends this page's HTML once, then waits 30 minutes", async () => {
  const stale = { ...TRACKED_INR, needs_browser_refresh: true };
  const storage = {};
  const env = makeEnv({ quickPrice: stale, storage });
  await tick(); await tick(); await tick();
  const ingests = env.sent.filter((m) => m.path.endsWith("/ingest"));
  assert.strictEqual(ingests.length, 1);
  assert.strictEqual(ingests[0].body.html, "<html><body>rendered page</body></html>");
  const again = makeEnv({ quickPrice: stale, storage });   // same browser profile, a moment later
  await tick(); await tick(); await tick();
  assert.strictEqual(again.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
});

test("an untracked page sends nothing to the backend except the price lookup", async () => {
  const env = makeEnv({ quickPrice: { is_tracked: false, url: "x", message: "not tracked" } });
  await tick(); await tick();
  assert.deepStrictEqual(env.sent.map((m) => m.path), ["/api/v1/extension/quick-price"]);
});

test("the manifest is the single store list: no second hardcoded list in content.js", () => {
  assert.ok(!/isEcomPage/.test(SOURCE), "content.js must not carry its own store list");
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "manifest.json"), "utf8"));
  const matches = manifest.content_scripts[0].matches.join(" ");
  for (const store of ["bestbuy.com", "target.com", "walmart.com", "newbalance.com", "rei.com", "jdsports.com", "myntra.com", "flipkart.com"]) {
    assert.ok(matches.includes(store), `${store} must be covered by the manifest`);
  }
  // only the local backend may be contacted by the extension itself
  assert.deepStrictEqual(manifest.host_permissions.sort(), [
    "http://127.0.0.1:8010/*", "http://127.0.0.1:8090/*",
    "http://localhost:8010/*", "http://localhost:8090/*",
  ]);
});


test("auto-capture is off by default: a product page that is not tracked sends only the price lookup", async () => {
  const env = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: true });
  await tick(); await tick(); await tick();
  assert.deepStrictEqual(env.sent.map((m) => m.path), ["/api/v1/extension/quick-price"]);
});

test("with the popup switch on, a product page is sent once, then not again for six hours", async () => {
  const storage = { ph_auto_capture: true };
  const env = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: true, storage });
  await tick(); await tick(); await tick();
  const ingests = env.sent.filter((m) => m.path.endsWith("/ingest"));
  assert.strictEqual(ingests.length, 1);
  assert.strictEqual(ingests[0].body.html, "<html><body>rendered page</body></html>");
  const again = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: true, storage });
  await tick(); await tick(); await tick();
  assert.strictEqual(again.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
});

test("with the switch on, a page without product markup (category, article) is never sent", async () => {
  const env = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: false, storage: { ph_auto_capture: true } });
  await tick(); await tick(); await tick();
  assert.strictEqual(env.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
});

test("a client-rendered page whose price appears after the first read is still captured (it waits for a price signal)", async () => {
  const storage = { ph_auto_capture: true };
  const env = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: 4, storage });   // markup shows up on the 5th lookup, i.e. after document_idle
  await tick(); await tick(); await tick();
  assert.strictEqual(env.sent.filter((m) => m.path.endsWith("/ingest")).length, 1);
  assert.ok(storage.ph_auto_at, "success is stamped");
});

test("a page that never gets a price signal is not sent and is not locked out", async () => {
  const storage = { ph_auto_capture: true };
  const env = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: 1000, storage });
  await tick(); await tick(); await tick();
  assert.strictEqual(env.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
  assert.ok(!storage.ph_auto_at, "nothing stamped");
});

test("an empty first read (the server found no price) does not start the six-hour lock-out", async () => {
  const storage = { ph_auto_capture: true };
  const first = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: true, ingestOk: false, storage });
  await tick(); await tick(); await tick();
  assert.strictEqual(first.sent.filter((m) => m.path.endsWith("/ingest")).length, 1);
  assert.ok(!storage.ph_auto_at, "a failed ingest must not stamp the page");
  const second = makeEnv({ quickPrice: { is_tracked: false }, productMarkup: true, ingestOk: true, storage });   // visited again a moment later
  await tick(); await tick(); await tick();
  assert.strictEqual(second.sent.filter((m) => m.path.endsWith("/ingest")).length, 1);
  assert.ok(storage.ph_auto_at, "the success is stamped");
});

test("a failed refresh of a tracked page does not start the 30-minute lock-out; a success does", async () => {
  const stale = { ...TRACKED_INR, needs_browser_refresh: true };
  const storage = {};
  makeEnv({ quickPrice: stale, ingestOk: false, storage, productMarkup: true });
  await tick(); await tick(); await tick();
  assert.ok(!storage.ph_refresh_at, "failed ingest leaves no stamp");
  makeEnv({ quickPrice: stale, ingestOk: true, storage, productMarkup: true });
  await tick(); await tick(); await tick();
  assert.ok(storage.ph_refresh_at, "successful ingest is stamped");
});

test("Open store from the dashboard: the marker fragment makes the extension read a tracked page even when it is fresh, and only for that listing id", async () => {
  const fresh = { ...TRACKED_INR, listing_id: 41, needs_browser_refresh: false };
  const env = makeEnv({ quickPrice: fresh, hash: "#pricehound=41" });
  await tick(); await tick(); await tick();
  assert.strictEqual(env.sent.filter((m) => m.path.endsWith("/ingest")).length, 1);
  const other = makeEnv({ quickPrice: fresh, hash: "#pricehound=42" });   // another listing's id on this page: ignored
  await tick(); await tick(); await tick();
  assert.strictEqual(other.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
  const none = makeEnv({ quickPrice: { is_tracked: false, url: "x" }, hash: "#pricehound=41" });   // an untracked page is never read on request
  await tick(); await tick(); await tick();
  assert.strictEqual(none.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
});

test("Open store: a request stored by the dashboard bridge is honoured once, and an expired one never", async () => {
  const fresh = { ...TRACKED_INR, listing_id: 41, needs_browser_refresh: false };
  const storage = { ph_open_requests: { 41: Date.now() + 60000 } };
  const env = makeEnv({ quickPrice: fresh, storage });
  await tick(); await tick(); await tick();
  assert.strictEqual(env.sent.filter((m) => m.path.endsWith("/ingest")).length, 1);
  assert.ok(!storage.ph_open_requests[41], "consumed");
  const expired = makeEnv({ quickPrice: fresh, storage: { ph_open_requests: { 41: Date.now() - 1 } } });
  await tick(); await tick(); await tick();
  assert.strictEqual(expired.sent.filter((m) => m.path.endsWith("/ingest")).length, 0);
});

// ── the read note (shown after the owner asked for a page to be read) ─────────────────────────────────────────────
const OWNER_ASKED = () => ({ ...TRACKED_INR, listing_id: 41, needs_browser_refresh: false });
const noteOf = (env) => env.nodes["pricehound-read-notice"];

test("the read note has a labelled close button (24 px or more) and hides itself after 12 seconds", async () => {
  const env = makeEnv({ quickPrice: OWNER_ASKED(), hash: "#pricehound=41", productMarkup: true });
  await tick(); await tick(); await tick();
  const note = noteOf(env);
  assert.ok(note, "the note is shown");
  assert.ok(note.children[0].textContent.includes("price read"), note.children[0].textContent);
  const close = env.nodes["ph-notice-close"];
  assert.ok(close, "close button is in the note");
  assert.strictEqual(close.attrs["aria-label"], "Close note");
  assert.ok(parseInt(close.style.minWidth, 10) >= 24 && parseInt(close.style.minHeight, 10) >= 24, JSON.stringify(close.style));
  // the note is drawn again for each message ("reading..." then "price read"); the newest one is the one on screen, so its timer is the one to fire
  const hide = env.timers.filter((t) => t.ms === 12000).pop();
  assert.ok(hide, "a 12-second hide is scheduled");
  hide.fn();   // the timer fires
  assert.strictEqual(noteOf(env), undefined, "the note is gone after 12 seconds");
});

test("the close button removes the note and keeps it hidden on that store for 7 days; other stores still get it", async () => {
  const storage = {};
  const env = makeEnv({ quickPrice: OWNER_ASKED(), hash: "#pricehound=41", productMarkup: true, storage });
  await tick(); await tick(); await tick();
  assert.ok(noteOf(env));
  env.nodes["ph-notice-close"].listeners.click();
  assert.strictEqual(noteOf(env), undefined, "removed by the cross");
  const until = storage.ph_notice_hidden["www.bestbuy.com"];
  assert.ok(until > Date.now() + 6 * 24 * 3600 * 1000 && until < Date.now() + 8 * 24 * 3600 * 1000, String(until));
  assert.ok(!storage.ph_card_hidden, "the corner card's own dismissal is not touched");

  const again = makeEnv({ quickPrice: OWNER_ASKED(), hash: "#pricehound=41", productMarkup: true, storage });
  await tick(); await tick(); await tick();
  assert.strictEqual(noteOf(again), undefined, "a later read on the same store shows no note");
  assert.ok(again.sent.filter((m) => m.path.endsWith("/ingest")).length === 1, "the read itself still happens");

  const other = makeEnv({ hostname: "www.target.com", quickPrice: { ...OWNER_ASKED(), dashboard_url: undefined }, hash: "#pricehound=41", productMarkup: true, storage });
  await tick(); await tick(); await tick();
  assert.ok(noteOf(other), "another store still shows the note");
});
