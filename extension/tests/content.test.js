// Runs extension/content.js for real inside Node with a minimal simulated browser (window, document, chrome.*).
//   node --test extension/tests
// This is NOT a substitute for loading the extension in Chrome (see extension/TESTING.md); it checks the logic a real page would run.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");

function makeEnv({ hostname = "www.bestbuy.com", pathname = "/product/x", quickPrice, ingestOk = true, storage = {}, productMarkup = false }) {
  const sent = [];
  const nodes = {};
  const body = { children: [], appendChild(el) { this.children.push(el); if (el.id) nodes[el.id] = el; for (const c of el.children || []) if (c.id) nodes[c.id] = c; } };
  const mk = (tag) => ({ tag, style: {}, children: [], id: "", innerHTML: "", innerText: "", appendChild(el) { this.children.push(el); if (el.id) nodes[el.id] = el; }, remove() { delete nodes[this.id]; }, addEventListener() {}, listeners: {} });
  const document = {
    title: "Test page",
    documentElement: { outerHTML: "<html><body>rendered page</body></html>" },
    // only present when the simulated page carries product markup (JSON-LD Product / og:type product)
    ...(productMarkup ? { querySelector: () => ({}), querySelectorAll: () => [] } : {}),
    body,
    createElement: mk,
    getElementById(id) {
      if (nodes[id]) return nodes[id];
      // buttons live inside the card's innerHTML; expose the ones the script wires up
      const card = Object.values(nodes).find((n) => typeof n.innerHTML === "string");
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
        else cb({ ok: ingestOk, status: ingestOk ? 200 : 500, data: { success: ingestOk } });
      },
    },
    storage: {
      local: {
        get(keys, cb) { const out = {}; for (const k of keys) if (k in storage) out[k] = storage[k]; cb(out); },
        set(obj) { Object.assign(storage, obj); },
      },
    },
  };
  const window = { location: { href: `https://${hostname}${pathname}?utm_source=x`, hostname, origin: `https://${hostname}`, pathname } };
  const sandbox = { window, document, chrome, console, setTimeout: (fn) => fn(), Number, String, Date, Intl, Math, encodeURIComponent, isFinite: Number.isFinite, Promise, JSON, Object };
  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);
  const overlayHtml = () => {
    const root = nodes["pricehound-overlay-root"];
    return root && root.children[0] ? root.children[0].innerHTML : "";
  };
  return { sent, storage, overlayHtml, nodes };
}

const tick = () => new Promise((r) => setImmediate(r));

const TRACKED_INR = {
  is_tracked: true, product_id: 7, current_price: 1999, currency: "INR", deal_rating: "FAIR_PRICE", historical_low_90d: 1799,
  source_label: "your browser", last_seen_at: new Date(Date.now() - 5 * 60000).toISOString(), needs_browser_refresh: false,
  best_competitor: null,
};

test("an INR price is shown as INR, never with a made-up dollar sign", async () => {
  const env = makeEnv({ quickPrice: TRACKED_INR });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(html.includes("₹"), html);
  assert.ok(!html.includes("$"), "no dollar sign for an INR listing");
  assert.ok(html.includes("Seen in your browser"), html);
});

test("an unknown currency shows the bare number, not a currency symbol", async () => {
  const env = makeEnv({ quickPrice: { ...TRACKED_INR, currency: null, historical_low_90d: null } });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(html.includes("1999.00") && !html.includes("$") && !html.includes("₹"), html);
});

test("hostile backend strings are escaped before they reach the page", async () => {
  const evil = { ...TRACKED_INR, currency: "USD", deal_rating: "<img src=x onerror=alert(1)>", source_label: "<script>alert(2)</script>",
    best_competitor: { price: 10, currency: "USD", store_name: "<b onmouseover=alert(3)>Shop</b>" } };
  const env = makeEnv({ quickPrice: evil });
  await tick(); await tick();
  const html = env.overlayHtml();
  assert.ok(!/<img src=x/.test(html) && !/<script>alert/.test(html) && !/<b onmouseover/.test(html), html);
  assert.ok(html.includes("&lt;"), html);
});

test("a competitor priced in another currency is never subtracted as a saving", async () => {
  const env = makeEnv({ quickPrice: { ...TRACKED_INR, best_competitor: { price: 10, currency: "USD", store_name: "OtherShop" } } });
  await tick(); await tick();
  assert.ok(!env.overlayHtml().includes("Cheaper"), env.overlayHtml());
  const same = makeEnv({ quickPrice: { ...TRACKED_INR, best_competitor: { price: 1500, currency: "INR", store_name: "OtherShop" } } });
  await tick(); await tick();
  assert.ok(same.overlayHtml().includes("Cheaper"), same.overlayHtml());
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
  assert.deepStrictEqual(manifest.host_permissions.sort(), ["http://127.0.0.1:8000/*", "http://localhost:8000/*"]);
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
