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
    "datadome", "captcha-delivery", "_incapsula_", "verify you are human", "are you a human", "robot check",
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

  const AUTO_EVERY_MINUTES = 120;

  // A product page that no longer exists often redirects to the store's home page or to another site. After the tab loaded, if it ended up
  // on the home page (or another host) while the address asked for was deeper, it is not the product: record that, do not read the home page.
  function redirectedAway(itemUrl, finalUrl) {
    try {
      const a = new URL(itemUrl), b = new URL(finalUrl);
      const strip = (h) => h.toLowerCase().replace(/^www\./, "");
      if (strip(a.hostname) !== strip(b.hostname)) return true;
      const deep = a.pathname.replace(/\/+$/, "").length > 1;
      const home = b.pathname.replace(/\/+$/, "").length === 0;
      return deep && home;
    } catch (e) {
      return false;
    }
  }
  // A run saves a heartbeat time at least every few seconds. A run marked "running" whose heartbeat is older than this is not alive any more
  // (the browser stopped the extension's worker): the extension picks it up again, and the popup offers Reset.
  const HEARTBEAT_STALE_MS = 30000;
  function isStaleRun(state, now) {
    const st = state || {};
    return !!st.running && now - (Number(st.heartbeat) || 0) > HEARTBEAT_STALE_MS;
  }

  // Should an automatic (alarm-driven) run start now? Never while a run is active, never while a store's check is waiting for the person,
  // and not again within ~100 minutes of the last finished run. `state` is the saved ph_queue record.
  function shouldAutoRun(enabled, state, now) {
    if (!enabled) return false;
    const st = state || {};
    if (st.running && !isStaleRun(st, now)) return false;
    if (st.needsYou) return false;
    if (st.finishedAt && now - st.finishedAt < 100 * 60 * 1000) return false;
    return true;
  }

  // ── backend address (a stored popup setting) ──────────────────────────────────────────────────────────────────
  // The extension may only ever talk to the person's own PriceHound on this computer: http, loopback host, a port manifest.json grants.
  const DEFAULT_BACKEND_URL = "http://127.0.0.1:8010";
  const ALLOWED_BACKEND_PORTS = ["8010", "8090"];
  const ALLOWED_BACKEND_HOSTS = ["127.0.0.1", "localhost"];

  // Returns the clean origin ("http://127.0.0.1:8010") or null when the text is not an acceptable backend address.
  function normalizeBackendUrl(raw) {
    if (typeof raw !== "string" || !raw.trim()) return null;
    let u;
    try { u = new URL(raw.trim()); } catch (e) { return null; }
    if (u.protocol !== "http:" || u.username || u.password) return null;
    if (!ALLOWED_BACKEND_HOSTS.includes(u.hostname)) return null;
    if (!ALLOWED_BACKEND_PORTS.includes(u.port)) return null;
    if ((u.pathname && u.pathname !== "/") || u.search || u.hash) return null;
    return u.origin;
  }

  // ── per-URL outcome of a queue run ───────────────────────────────────────────────────────────────────────────
  const REASON_LABELS = {
    ingested: "read and saved",
    challenge: "shows a check: waiting for you in the open tab",
    challenge_skipped: "skipped: this store showed a check on an earlier page",
    no_price: "page read, no price found",
    not_product_page: "not a product page",
    no_featured_offer: "Amazon has no buy box for it (only See All Buying Options)",
    page_gone: "the store no longer has this page (404)",
    wrong_currency: "the page shows prices in another currency: set the store's currency to its own in the page's currency menu",
    not_openable: "not an openable web page",
    unreachable: "could not be loaded or read",
    moved: "the page has moved or is gone (it opened the store's home page)",
    banned: "the store has blocked this address: it is not contacted again for 14 days",
  };

  // What to do with a tab once it loaded: "challenge" (leave it for the person), "unreadable", or "send" (to the ingest endpoint).
  function decideRead(page) {
    if (!page || !page.html) return "unreadable";
    return looksLikeChallenge(page.html) ? "challenge" : "send";
  }

  // The summary of a finished run, saved as ph_last_run. `results` is ph_queue.results (url -> {reason, host}); `job` is the saved run.
  // Only hosts and short reason labels are kept: never a URL, never page content.
  const LAST_RUN_FAILURES_MAX = 5;
  function summarizeLastRun(job, results, finishedAt) {
    const list = Object.values(results || {}).filter((r) => r && typeof r === "object");
    const read = list.filter((r) => r.reason === "ingested").length;
    const failed = list.filter((r) => r.reason !== "ingested");
    const iso = (t) => new Date(Number(t) > 0 ? Number(t) : finishedAt).toISOString();
    return {
      source: job && job.trigger === "auto" ? "auto" : "manual",
      startedAt: iso(job && job.startedAt),
      finishedAt: iso(finishedAt),
      total: job && Array.isArray(job.items) ? job.items.length : list.length,
      rowsRead: read,
      rowsFailed: failed.length,
      failures: failed.slice(0, LAST_RUN_FAILURES_MAX).map((r) => ({
        host: String(r.host || "").slice(0, 100),
        reason: String(REASON_LABELS[r.reason] || r.reason || "unknown").slice(0, 120),
      })),
    };
  }

  // The popup line for the last run (plain text; the popup puts it in with textContent). Empty when no run is remembered.
  function formatLastRun(run) {
    if (!run || !run.finishedAt) return "";
    const t = Date.parse(run.finishedAt);
    const when = Number.isFinite(t) ? new Date(t).toLocaleString() : "unknown time";
    return "Last run: " + when + ", read " + (Number(run.rowsRead) || 0) + ", failed " + (Number(run.rowsFailed) || 0);
  }

  // The reason to record for an ingest response ({ok, status, data}); the backend's `reason` wins, else a coarse fallback.
  function reasonFromIngest(res) {
    if (res && res.ok && res.data && res.data.success) return "ingested";
    const r = res && res.data && res.data.reason;
    if (r === "not_product_page" || r === "no_price" || r === "wrong_currency" || r === "challenge" || r === "no_featured_offer" || r === "page_gone" || r === "banned") return r;
    return res && res.ok ? "no_price" : "unreachable";
  }

  // The coverage queue: one page per host first, then the rest, so a host that walls us costs one tab, not the run.
  function interleaveByHost(items) {
    const seen = new Set(), first = [], rest = [];
    for (const it of items) { const h = hostOf(it.url); if (seen.has(h)) rest.push(it); else { seen.add(h); first.push(it); } }
    return first.concat(rest);
  }

  const api = { redirectedAway, HEARTBEAT_STALE_MS, isStaleRun, DEFAULT_BACKEND_URL, ALLOWED_BACKEND_PORTS, normalizeBackendUrl, REASON_LABELS, decideRead, reasonFromIngest, interleaveByHost, AUTO_EVERY_MINUTES, shouldAutoRun, GAP_BETWEEN_PAGES_MS, GAP_SAME_STORE_MS, MAX_PAGES_PER_RUN, looksLikeChallenge, hostOf, waitBefore, isOpenable, summarizeLastRun, formatLastRun, LAST_RUN_FAILURES_MAX };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PHQueue = api;
})(typeof self !== "undefined" ? self : this);
