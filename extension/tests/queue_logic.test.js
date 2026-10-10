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
  for (const bad of ["javascript:alert(1)", "file:///etc/passwd", "chrome://settings", "http://127.0.0.1:8000/x", "http://localhost/x", "http://10.0.0.5/x", "not a url"]) {
    assert.equal(q.isOpenable(bad), false, bad);
  }
});

test("an automatic run never starts while one is active, while a store's check waits for the person, or too soon after the last run", () => {
  const now = 10_000_000_000;
  assert.equal(q.shouldAutoRun(false, {}, now), false);
  assert.equal(q.shouldAutoRun(true, undefined, now), true);
  assert.equal(q.shouldAutoRun(true, { running: true }, now), false);
  assert.equal(q.shouldAutoRun(true, { needsYou: { host: "kohls.com" } }, now), false);
  assert.equal(q.shouldAutoRun(true, { finishedAt: now - 60 * 60 * 1000 }, now), false);
  assert.equal(q.shouldAutoRun(true, { finishedAt: now - 6 * 60 * 60 * 1000 }, now), true);
});
