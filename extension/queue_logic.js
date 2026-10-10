// PriceHound — logic for "refresh my tracked products in this browser" (pure functions, no chrome.* calls, unit-tested in tests/queue_logic.test.js).
//
// The queue opens tracked product pages one at a time in the user's own browser and sends what the browser rendered to the local PriceHound.
// It never solves or hides a challenge: when a store shows one, the queue stops on that page so the PERSON can deal with it.

(function (root) {
  // Gaps are fixed and deliberately generous: one page at a time, and a longer pause before the same store is opened again.
  const GAP_BETWEEN_PAGES_MS = 15000;
  const GAP_SAME_STORE_MS = 60000;
  const MAX_PAGES_PER_RUN = 50;

  const CHALLENGE_MARKERS = [
    "px-captcha", "challenge-platform", "cf-turnstile", "g-recaptcha", "h-captcha", "hcaptcha",
    "datadome", "_incapsula_", "verify you are human", "are you a human", "robot check",
    "just a moment", "access denied", "unusual traffic", "press & hold", "press and hold",
  ];

  // A rendered product page is large; a short page that carries one of the markers is a challenge page, not a product page.
  function looksLikeChallenge(html) {
    if (typeof html !== "string" || html.length === 0) return false;
    if (html.length > 150000) return false;
    const low = html.toLowerCase();
    return CHALLENGE_MARKERS.some((m) => low.includes(m));
  }

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, "").toLowerCase(); } catch (e) { return ""; }
  }

  // Milliseconds to wait before opening `nextUrl`, given when each store was last opened (`lastOpened`: host -> epoch ms).
  function waitBefore(nextUrl, lastOpened, now) {
    const host = hostOf(nextUrl);
    const last = lastOpened[host];
    const sinceAny = Math.min(Infinity, ...Object.values(lastOpened).map((t) => now - t));
    let wait = Number.isFinite(sinceAny) ? Math.max(0, GAP_BETWEEN_PAGES_MS - sinceAny) : 0;
    if (last !== undefined) wait = Math.max(wait, GAP_SAME_STORE_MS - (now - last));
    return Math.max(0, wait);
  }

  // Only plain web pages of the stores the extension is allowed to run on are ever opened.
  function isOpenable(url) {
    try {
      const u = new URL(url);
      return (u.protocol === "https:" || u.protocol === "http:") && !!u.hostname && u.hostname !== "localhost" && !/^\d+\.\d+\.\d+\.\d+$/.test(u.hostname);
    } catch (e) { return false; }
  }

  const AUTO_EVERY_MINUTES = 360;

  // Should an automatic (alarm-driven) run start now? Never while a run is active, never while a store's check is waiting for the person,
  // and not again within ~5 hours of the last finished run. `state` is the saved ph_queue record.
  function shouldAutoRun(enabled, state, now) {
    if (!enabled) return false;
    const st = state || {};
    if (st.running) return false;
    if (st.needsYou) return false;
    if (st.finishedAt && now - st.finishedAt < 5 * 60 * 60 * 1000) return false;
    return true;
  }

  const api = { AUTO_EVERY_MINUTES, shouldAutoRun, GAP_BETWEEN_PAGES_MS, GAP_SAME_STORE_MS, MAX_PAGES_PER_RUN, looksLikeChallenge, hostOf, waitBefore, isOpenable };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PHQueue = api;
})(typeof self !== "undefined" ? self : this);
