// The size selector reader of extension/content.js, run against a small fake page (no store, no browser).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8");

function makeOption(text, { cls = "", attrs = {}, border = "rgb(200,200,200)" } = {}) {
  const el = {
    textContent: text, className: cls, parentElement: null, clicked: 0,
    getAttribute(n) { return n === "class" ? cls : (n in attrs ? attrs[n] : null); },
    querySelector: () => null,
    click() { this.clicked += 1; },
    border,
  };
  return el;
}

function load(optionsEls, labelText = "SELECT US MEN'S SIZE") {
  const parent = { getAttribute: () => null, previousElementSibling: { textContent: labelText }, parentElement: null };
  optionsEls.forEach((o) => { o.parentElement = parent; });
  const noise = [{ textContent: "Favorite", parentElement: null, getAttribute: () => null, querySelector: () => null }];
  const document = { title: "t", documentElement: { outerHTML: "<html></html>" }, body: { appendChild() {} }, createElement: () => ({ style: {}, children: [], appendChild() {}, remove() {}, setAttribute() {}, addEventListener() {} }),
    querySelector: () => null, getElementById: () => null, querySelectorAll: () => [...noise, ...optionsEls] };
  const window = { location: { href: "https://shop.example/p/1", hostname: "shop.example", origin: "https://shop.example", pathname: "/p/1", hash: "" }, setTimeout() {} };
  const chrome = { runtime: { lastError: null, onMessage: { addListener() {} }, sendMessage() {} }, storage: { local: { get(k, cb) { cb({}); }, set() {} } } };
  const getComputedStyle = (el) => ({ borderTopColor: el.border, backgroundColor: "rgb(255,255,255)", color: "rgb(0,0,0)" });
  const sandbox = { window, document, chrome, console, getComputedStyle, setTimeout: (fn) => fn(), Number, String, Date, Intl, Math, encodeURIComponent, isFinite: Number.isFinite, Promise, JSON, Object, Array, Map, RegExp };
  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);
  return window.__phSize;
}

const sizes = (list, chosenAttr) => list.map((t) => makeOption(t, t === chosenAttr ? { attrs: { "aria-pressed": "true" } } : {}));

test("the option the page marks as pressed is the selected size, and every size offered is listed", () => {
  const { detectSizeSelector } = load(sizes(["3", "3.5", "4", "4.5", "5"], "4.5"));
  const got = detectSizeSelector();
  assert.strictEqual(got.selected, "4.5");
  assert.strictEqual(JSON.stringify(got.options.map((o) => o.label)), JSON.stringify(["3", "3.5", "4", "4.5", "5"]));
  assert.ok(got.options.every((o) => o.available));
});

test("no option marked: the selected size stays null, never a guess", () => {
  const { detectSizeSelector } = load(sizes(["3", "3.5", "4", "4.5", "5"], null));
  assert.strictEqual(detectSizeSelector().selected, null);
});

test("sold-out and disabled options are listed as not available", () => {
  const opts = [makeOption("7"), makeOption("7.5", { cls: "size sold-out" }), makeOption("8", { attrs: { disabled: "" } }), makeOption("8.5")];
  const got = load(opts).detectSizeSelector();
  assert.strictEqual(JSON.stringify(got.options.map((o) => o.available)), JSON.stringify([true, false, false, true]));
});

test("a choice shown only by one differently drawn option (a dark outline) is found", () => {
  const opts = ["3", "3.5", "4", "4.5", "5"].map((t) => makeOption(t, { border: t === "4.5" ? "rgb(0,0,0)" : "rgb(220,220,220)" }));
  assert.strictEqual(load(opts).detectSizeSelector().selected, "4.5");
});

test("a group that is not about sizes (no 'size' label, only three numbers) is ignored", () => {
  const got = load(sizes(["1", "2", "3"], "2"), "QUANTITY").detectSizeSelector();
  assert.strictEqual(got, null);
});

test("sizes compare the same whatever the writing", () => {
  const { normSize } = load(sizes(["3", "4", "5"], null));
  assert.strictEqual(normSize("US 9.5"), normSize(" 9.5 "));
});
