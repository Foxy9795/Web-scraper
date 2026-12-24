// node --test extension/tests
const test = require("node:test");
const assert = require("node:assert");
const q = require("../queue_logic.js");

test("a short page with a challenge marker is a challenge, a full product page that merely mentions one is not", () => {
  assert.equal(q.looksLikeChallenge("<html><body><div id='px-captcha'></div></body></html>"), true);
  assert.equal(q.looksLikeChallenge("<html><title>Just a moment...</title></html>"), true);
  assert.equal(q.looksLikeChallenge("<html>" + "x".repeat(200000) + "captcha</html>"), false);
  assert.equal(q.looksLikeChallenge("<html><body><h1>Linen shirt</h1><span>$49.99</span></body></html>"), false);
  assert.equal(q.looksLikeChallenge(""), false);
  assert.equal(q.looksLikeChallenge(null), false);
});

test("pages are opened one at a time with a longer pause before the same store", () => {
  const now = 1_000_000;
  assert.equal(q.waitBefore("https://a.com/p/1", {}, now), 0);
  assert.equal(q.waitBefore("https://b.com/p/1", { "a.com": now - 5000 }, now), q.GAP_BETWEEN_PAGES_MS - 5000);
  assert.equal(q.waitBefore("https://b.com/p/1", { "a.com": now - 20000 }, now), 0);
  assert.equal(q.waitBefore("https://www.a.com/p/2", { "a.com": now - 20000 }, now), q.GAP_SAME_STORE_MS - 20000);
});

test("only ordinary web pages are opened", () => {
  assert.equal(q.isOpenable("https://www.example-store.com/p/1"), true);
  for (const bad of ["javascript:alert(1)", "file:///etc/passwd", "chrome://settings", "http://localhost/x", "http://10.0.0.5/x", "not a url"]) {
    assert.equal(q.isOpenable(bad), false, bad);
  }
});

test("an automatic run never starts while one is active, while a store's check waits for the person, or too soon after the last run", () => {
  const now = 10_000_000_000;
  assert.equal(q.shouldAutoRun(false, {}, now), false);
  assert.equal(q.shouldAutoRun(true, undefined, now), true);
  assert.equal(q.shouldAutoRun(true, { running: true, heartbeat: now - 1000 }, now), false);
  assert.equal(q.shouldAutoRun(true, { needsYou: { host: "kohls.com" } }, now), false);
  assert.equal(q.shouldAutoRun(true, { finishedAt: now - 60 * 60 * 1000 }, now), false);
  assert.equal(q.shouldAutoRun(true, { finishedAt: now - 6 * 60 * 60 * 1000 }, now), true);
});

test("the backend address is loopback http on a granted port, nothing else", () => {
  assert.equal(q.DEFAULT_BACKEND_URL, "http://127.0.0.1:8010");
  assert.equal(q.normalizeBackendUrl("http://127.0.0.1:8010"), "http://127.0.0.1:8010");
  assert.equal(q.normalizeBackendUrl(" http://localhost:8010/ "), "http://localhost:8010");
  assert.equal(q.normalizeBackendUrl("http://localhost:8090/"), "http://localhost:8090");
  for (const bad of ["https://127.0.0.1:8010", "http://evil.example:8010", "http://127.0.0.1.evil.com:8010", "http://127.0.0.1:9999", "http://127.0.0.1", "http://user:pw@127.0.0.1:8010",
    "http://127.0.0.1:8010/api", "http://127.0.0.1:8010/?x=1", "http://192.168.1.5:8010", "http://[::1]:8010", "", null, "ftp://127.0.0.1:8010"]) {
    assert.equal(q.normalizeBackendUrl(bad), null, String(bad));
  }
});

test("a page that shows a check is left for the person; a readable page is sent; nothing readable is unreadable", () => {
  assert.equal(q.decideRead(null), "unreadable");
  assert.equal(q.decideRead({ html: "" }), "unreadable");
  assert.equal(q.decideRead({ html: "<html><title>Just a moment...</title></html>" }), "challenge");
  assert.equal(q.decideRead({ html: "<html><body>Shirt $49</body></html>" }), "send");
});

test("every ingest answer maps to one recorded reason", () => {
  assert.equal(q.reasonFromIngest({ ok: true, data: { success: true } }), "ingested");
  assert.equal(q.reasonFromIngest({ ok: true, data: { success: false, reason: "not_product_page" } }), "not_product_page");
  assert.equal(q.reasonFromIngest({ ok: true, data: { success: false, reason: "no_price" } }), "no_price");
  assert.equal(q.reasonFromIngest({ ok: true, data: { success: false } }), "no_price");
  assert.equal(q.reasonFromIngest({ ok: false, status: 0, data: null }), "unreachable");
  for (const r of ["ingested", "challenge", "challenge_skipped", "no_price", "not_product_page", "not_openable", "unreachable"]) assert.ok(q.REASON_LABELS[r], r);
});

test("the coverage queue opens one page per store before a second page of any store", () => {
  const items = [{ url: "https://a.com/1" }, { url: "https://a.com/2" }, { url: "https://www.b.com/1" }, { url: "https://b.com/2" }, { url: "https://c.com/1" }];
  assert.deepStrictEqual(q.interleaveByHost(items).map((i) => i.url), ["https://a.com/1", "https://www.b.com/1", "https://c.com/1", "https://a.com/2", "https://b.com/2"]);
});

test("a run whose heartbeat stopped is stale; a fresh one and a finished one are not", () => {
  const now = 1_000_000_000;
  assert.equal(q.isStaleRun({ running: true, heartbeat: now - 31000 }, now), true);
  assert.equal(q.isStaleRun({ running: true, heartbeat: now - 5000 }, now), false);
  assert.equal(q.isStaleRun({ running: false, heartbeat: now - 999999 }, now), false);
  assert.equal(q.isStaleRun(null, now), false);
  assert.equal(q.shouldAutoRun(true, { running: true, heartbeat: now - 5000 }, now), false);      // live run: no second one
  assert.equal(q.shouldAutoRun(true, { running: true, heartbeat: now - 60000 }, now), true);       // stale run: the automatic start may take over
});

test("a product address that redirects to the store's home page or to another site is recognised as moved", () => {
  assert.equal(q.redirectedAway("https://www.brooksbrothers.com/product/shirt-1", "https://brooksbrothers.com/"), true);
  assert.equal(q.redirectedAway("https://www.shop.com/p/a", "https://www.other.com/p/a"), true);
  assert.equal(q.redirectedAway("https://www.shop.com/p/a", "https://shop.com/p/a?x=1"), false);        // www and query changes are not a move
  assert.equal(q.redirectedAway("https://www.shop.com/p/a", "https://shop.com/en/p/a-renamed"), false);   // a deeper page is still a page
  assert.equal(q.redirectedAway("https://www.shop.com/", "https://shop.com/"), false);                    // the address itself was a home page
  assert.equal(q.redirectedAway("not a url", "also not"), false);
});

test("the last-run summary counts read and failed rows, keeps at most five failures, and never a URL", () => {
  const finishedAt = Date.parse("2026-10-28T10:00:00.000Z");
  const results = {
    "https://www.a.com/p/1?ref=x": { reason: "ingested", host: "a.com", at: 1 },
    "https://www.b.com/p/1": { reason: "challenge", host: "b.com", at: 2 },
    "https://www.c.com/p/1": { reason: "no_price", host: "c.com", at: 3 },
    "https://www.d.com/p/1": { reason: "moved", host: "d.com", at: 4 },
    "https://www.e.com/p/1": { reason: "unreachable", host: "e.com", at: 5 },
    "https://www.f.com/p/1": { reason: "not_product_page", host: "f.com", at: 6 },
    "https://www.g.com/p/1": { reason: "unreachable", host: "g.com", at: 7 },
  };
  const job = { items: Array.from({ length: 8 }, (_, i) => ({ url: "https://x.com/" + i })), trigger: "auto", startedAt: Date.parse("2026-10-28T09:50:00.000Z") };
  const run = q.summarizeLastRun(job, results, finishedAt);
  assert.deepEqual(
    { source: run.source, total: run.total, rowsRead: run.rowsRead, rowsFailed: run.rowsFailed, startedAt: run.startedAt, finishedAt: run.finishedAt },
    { source: "auto", total: 8, rowsRead: 1, rowsFailed: 6, startedAt: "2026-10-28T09:50:00.000Z", finishedAt: "2026-10-28T10:00:00.000Z" },
  );
  assert.equal(run.failures.length, q.LAST_RUN_FAILURES_MAX);
  assert.deepEqual(run.failures[0], { host: "b.com", reason: q.REASON_LABELS.challenge });
  assert.ok(!JSON.stringify(run).includes("http") && !JSON.stringify(run).includes("?ref"), "no URL");
});

test("a run without a saved origin is manual; an empty run is all zeros", () => {
  const finishedAt = Date.parse("2026-10-28T10:00:00.000Z");
  const run = q.summarizeLastRun({ items: [] }, {}, finishedAt);
  assert.deepEqual([run.source, run.total, run.rowsRead, run.rowsFailed, run.failures], ["manual", 0, 0, 0, []]);
  assert.equal(q.summarizeLastRun({ trigger: "auto" }, undefined, finishedAt).source, "auto");
});

test("the popup line reads 'Last run: <time>, read N, failed M' and is empty when nothing is remembered", () => {
  assert.equal(q.formatLastRun(null), "");
  assert.equal(q.formatLastRun({}), "");
  const line = q.formatLastRun({ finishedAt: "2026-10-28T10:00:00.000Z", rowsRead: 5, rowsFailed: 2 });
  assert.match(line, /^Last run: .+, read 5, failed 2$/);
});
