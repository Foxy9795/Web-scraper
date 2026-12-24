// PriceHound Gen 6 Content Script & Inline Retailer Overlay
// Handles:
// 1. Live page DOM extraction for popup ingestion
// 2. View-frequency tracker & Wishlist-to-Tracked auto-conversion prompt (>=3 visits)
// 3. An optional small price note (popup switch, off by default): facts only, no ratings

(function () {
  const DASHBOARD_URL = "http://localhost:3010";   // last resort only: the server sends the real link (FRONTEND_URL)
  const currentUrl = window.location.href;

  // Everything that comes back from the backend ends up inside a retailer page, so it is treated as untrusted:
  // text is HTML-escaped and numbers are coerced before they are interpolated into the overlay markup.
  const escapeHtml = (value) =>
    String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[ch]));
  // Currency comes from the listing itself. An unknown currency prints the bare number: never a made-up "$".
  const formatMoney = (value, currency) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return null;
    const code = String(currency || "").toUpperCase();
    if (!/^[A-Z]{3}$/.test(code)) return n.toFixed(2);
    try {
      return new Intl.NumberFormat(undefined, { style: "currency", currency: code }).format(n);
    } catch (e) {
      return code + " " + n.toFixed(2);
    }
  };
  const ageText = (iso) => {
    const t = Date.parse(iso || "");
    if (!Number.isFinite(t)) return "";
    const mins = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (mins < 2) return "just now";
    if (mins < 120) return mins + " min ago";
    const hours = Math.round(mins / 60);
    return hours < 48 ? hours + " h ago" : Math.round(hours / 24) + " days ago";
  };

  // Backend calls are relayed through the background service worker (content scripts are bound by the page's
  // CORS policy; the worker has host permission for the local backend and attaches the optional API key).
  function backendRequest(path, { method = "GET", query = null, body = null } = {}) {
    return new Promise((resolve, reject) => {
      try {
        chrome.runtime.sendMessage({ type: "PH_FETCH", path, method, query, body }, (response) => {
          if (chrome.runtime.lastError || !response) {
            reject(new Error((chrome.runtime.lastError && chrome.runtime.lastError.message) || "No response"));
          } else {
            resolve(response);
          }
        });
      } catch (err) {
        reject(err);
      }
    });
  }


  // ---- Sizes. The price of a sized product (a sneaker, a shirt) belongs to the size selected on the page, so the page's size selector is read with every reading:
  // `selected` is the option the page marks as chosen (never guessed: null when none or more than one is marked) and `options` is every size offered.
  const SIZE_TEXT = /^(?:\d{1,2}(?:\.\d)?|\d{1,2}\s?(?:uk|us|eu|y|c|w|m)|xxs|xs|s|m|l|xl|xxl|xxxl|[2-6]xl|os|one size|small|medium|large)$/i;
  const SOLD_OUT = /sold[-_ ]?out|unavailable|out[-_ ]of[-_ ]stock|disabled|inactive|na\b/i;
  const CHOSEN = /(?:^|[-_ ])(selected|active|is-selected|checked|current|chosen)(?:$|[-_ ])/i;

  function normSize(text) {
    return String(text == null ? "" : text).replace(/\s+/g, " ").trim().toLowerCase().replace(/^(us|uk|eu|men'?s|women'?s)\s+/, "").slice(0, 16);
  }

  function optionState(el) {
    const cls = String((el.getAttribute && el.getAttribute("class")) || el.className || "");
    const attr = (n) => (el.getAttribute ? el.getAttribute(n) : null);
    const input = el.querySelector ? el.querySelector("input[type=radio],input[type=checkbox]") : null;
    const disabled = attr("disabled") !== null || attr("aria-disabled") === "true" || !!(input && input.disabled) || SOLD_OUT.test(cls);
    const chosen = attr("aria-pressed") === "true" || attr("aria-checked") === "true" || attr("aria-selected") === "true" || attr("data-selected") === "true" || !!(input && input.checked) || CHOSEN.test(cls);
    return { disabled, chosen };
  }

  // The size selector: the group of 3+ short, size-looking options that share a parent. Returns { options: [{label, available, el}], selected: label|null } or null.
  function detectSizeSelector() {
    try {
      if (typeof document.querySelectorAll !== "function") return null;
      const candidates = Array.from(document.querySelectorAll("button, [role=radio], [role=option], li, label, a"))
        .filter((el) => SIZE_TEXT.test(String(el.textContent || "").replace(/\s+/g, " ").trim()));
      const groups = new Map();
      candidates.forEach((el) => {
        const key = el.parentElement;
        if (!key) return;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(el);
      });
      let best = null;
      groups.forEach((els, parent) => {
        if (els.length < 3) return;
        let near = parent;
        let text = "";
        for (let i = 0; i < 4 && near; i += 1, near = near.parentElement) text += " " + String((near.getAttribute && near.getAttribute("aria-label")) || "") + " " + String(near.previousElementSibling ? near.previousElementSibling.textContent || "" : "");
        const labelled = /size/i.test(text.slice(0, 400));
        // a row of bare numbers is a size run only when the page calls it a size; "quantity" / "servings" / "count" rows (1 2 3 4 5 21) are not sizes
        if (els.every((el) => /^\d{1,2}(?:\.\d)?$/.test(String(el.textContent || "").replace(/\s+/g, " ").trim())) && (!labelled || /quantit|qty|serving|count|pack/i.test(text.slice(0, 400)))) return;
        const score = els.length + (labelled ? 100 : 0);
        if (!best || score > best.score) best = { els, score, labelled };
      });
      if (!best || (!best.labelled && best.els.length < 4)) return null;
      const options = best.els.slice(0, 60).map((el) => {
        const st = optionState(el);
        return { label: String(el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 16), available: !st.disabled, chosen: st.chosen, el };
      });
      let chosen = options.filter((o) => o.chosen);
      if (chosen.length === 0 && typeof getComputedStyle === "function") {
        // no attribute marks the choice: the one option drawn differently from all the others (a dark outline on one square) is the chosen one
        const sig = (o) => { const cs = getComputedStyle(o.el); return [cs.borderTopColor, cs.backgroundColor, cs.color].join("|"); };
        const sigs = options.map(sig);
        const counts = {};
        sigs.forEach((s) => { counts[s] = (counts[s] || 0) + 1; });
        const odd = options.filter((o, i) => counts[sigs[i]] === 1);
        if (odd.length === 1 && options.length >= 4) chosen = odd;
      }
      return { options, selected: chosen.length === 1 ? chosen[0].label : null };
    } catch (e) {
      return null;
    }
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  try { window.__phSize = { detectSizeSelector, normSize }; } catch (e) { /* not available */ }      // read by the offline tests

  // ---- A category / search page with many products (Alternate's "iPhone 17 Pro" list): the card whose title is the tracked product is found by its words, and only
  // a link on the SAME store is returned. Every significant word of the tracked title (model, capacity, colour) must appear in the card's text; no match = no link.
  function bestCardLink(titleHint) {
    try {
      const joinUnits = (t) => t.replace(/(\d)\s+(gb|tb)\b/g, "$1$2");
      const words = joinUnits(String(titleHint || "").toLowerCase()).replace(/[()\[\],]/g, " ").split(/\s+/).filter((w) => w.length > 1);
      if (words.length < 2) return null;
      // a card often leaves the brand out ("iPhone 17 Pro 256GB" for "Apple iPhone 17 Pro ..."): the first word of a longer title is not required
      const required = words.length >= 4 ? words.slice(1) : words;
      // a card that adds a model-tier word the tracked title does not have is another product ("Pro Max" / "Plus" / "Mini" for "Pro")
      const tiers = ["max", "plus", "mini", "ultra", "lite", "fe", "pro", "air", "case", "cover", "protector", "glass", "charger", "cable", "adapter", "stand", "holder", "strap", "skin"].filter((t) => !words.includes(t));
      let best = null;
      document.querySelectorAll("a[href]").forEach((a) => {
        let href;
        try { href = new URL(a.getAttribute("href"), window.location.href); } catch (e) { return; }
        if (href.hostname.replace(/^www\./, "") !== window.location.hostname.replace(/^www\./, "")) return;
        if (href.pathname === window.location.pathname) return;
        const card = a.closest("li, article, [class*=product], [class*=card], [class*=item]") || a;
        const text = joinUnits(String(card.textContent || "").toLowerCase().replace(/\s+/g, " "));
        if (text.length > 1200) return;
        const tokens = new Set(text.replace(/[()\[\],.:;|/]/g, " ").split(" ").filter(Boolean));
        if (tiers.some((t) => tokens.has(t))) return;
        const hits = required.filter((w) => tokens.has(w)).length;      // whole words: "pro" is not "pro max" unless the tracked title says so (the server checks the product again)
        if (hits === required.length && (!best || text.length < best.len)) best = { href: href.href, len: text.length };
      });
      return best ? best.href : null;
    } catch (e) {
      return null;
    }
  }

  // Amazon "See All Buying Options" (no featured offer): the button is clicked once, as a shopper would, and the offers panel is read. Only NEW offers are used server-side.
  async function readBuyingOptions() {
    try {
      const btn = document.querySelector("#buybox-see-all-buying-choices a") || document.querySelector("#buybox-see-all-buying-choices input") || document.querySelector("#buybox-see-all-buying-choices-announce") || document.querySelector("#buybox-see-all-buying-choices");
      if (!btn || document.querySelector("#corePrice_feature_div .a-offscreen, #corePriceDisplay_desktop_feature_div .a-offscreen, #priceblock_ourprice")) return null;
      if (typeof btn.click === "function") btn.click();
      for (let i = 0; i < 10 && !document.querySelector("#aod-offer, #aod-pinned-offer"); i += 1) await sleep(500);
      const offers = [];
      document.querySelectorAll("#aod-pinned-offer, #aod-offer").forEach((el) => {
        const price = el.querySelector(".a-price .a-offscreen");
        if (!price) return;
        const seller = el.querySelector("#aod-offer-soldBy a, [id*=soldBy] a, #aod-offer-soldBy .a-size-small");
        const cond = String((el.querySelector("#aod-offer-heading, [id*=heading]") || {}).textContent || "").toLowerCase();
        offers.push({ seller: seller ? seller.textContent.trim().slice(0, 80) : null, price_text: price.textContent.trim().slice(0, 40), condition: /used|renewed|refurb|open box|warehouse/.test(cond) ? "used" : /\bnew\b/.test(cond) ? "new" : "unknown" });
      });
      return offers.slice(0, 12);
    } catch (e) {
      return null;
    }
  }

  // The page, ready to send: when this listing is tracked at a size and the page shows another one, the pinned size is chosen with one ordinary click (what a
  // shopper does), the page gets a moment to update its price, and only then is it read. The "See All Buying Options" button is the only other thing clicked.
  async function pagePayload(extra, request) {
    if (request && request.titleHint && !looksLikeProductPage()) {
      const follow = bestCardLink(request.titleHint);
      if (follow) return { url: window.location.href, title: document.title, html: "follow", follow_url: follow };
    }
    // Clicks (the pinned size, See All Buying Options) happen only on a read the owner or the queue asked for (a request from the popup / queue, or an owner read of one listing); passive page captures never click.
    const mayClick = !!(request || (extra && extra.listing_id));
    let sizes = detectSizeSelector();
    try {
      if (mayClick && sizes && sizes.options.length) {
        const resp = await backendRequest("/api/v1/extension/quick-price", { query: { url: window.location.href } });
        const pinned = resp && resp.ok && resp.data ? resp.data.pinned_size : null;
        if (pinned && normSize(sizes.selected) !== normSize(pinned)) {
          const target = sizes.options.find((o) => o.available && normSize(o.label) === normSize(pinned));
          if (target && typeof target.el.click === "function") {
            target.el.click();
            await sleep(900);
            sizes = detectSizeSelector() || sizes;
          }
        }
      }
    } catch (e) {
      // no pinned size known: the page is read as it is
    }
    const offers = mayClick ? await readBuyingOptions() : null;
    const body = Object.assign({ url: window.location.href, title: document.title, html: document.documentElement.outerHTML }, extra || {});
    if (offers && offers.length) body.other_offers = offers;
    if (sizes && sizes.options.length) {
      body.selected_options = { size: sizes.selected };
      body.size_options = sizes.options.map((o) => ({ label: o.label, available: o.available }));
    }
    return body;
  }

  // Listen for popup messages
  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request && request.action === "getPageData") {
      pagePayload(request.listingId ? { listing_id: Number(request.listingId) } : null, request).then((pageData) => sendResponse(pageData)).catch((e) => sendResponse({ error: e.message }));
      return true;
    }
    return false;
  });

  // Which stores this runs on is decided ONLY by the "matches" list in manifest.json (no second list here to forget).

  // Look the page up. A tracked page the server cannot refresh itself (or that went stale) is refreshed from what THIS browser is showing,
  // and (opt-in) an untracked product page is added. The small note below is separate: it is off unless the popup switch is on.
  // Reached through a category page's matching card (the owner asked for that listing to be read): read this product page for that listing.
  const followMatch = /(?:^#|&)pricehound-follow=(\d{1,12})(?:&|$)/.exec(String((window.location && window.location.hash) || ""));
  if (followMatch) {
    const wanted = Number(followMatch[1]);
    chrome.storage.local.get(["ph_follow_requests"], (r) => {
      const map = (r && r.ph_follow_requests) || {};
      const ok = (Number(map[wanted]) || 0) > Date.now();
      Object.keys(map).forEach((k) => { if ((Number(map[k]) || 0) <= Date.now()) delete map[k]; });      // expired permissions are dropped
      if (ok) { delete map[wanted]; chrome.storage.local.set({ ph_follow_requests: map }); readBecauseOwnerAsked(wanted, null); }
      else checkAndInjectOverlay(currentUrl);      // no permission stored: an ordinary page visit
    });
  } else checkAndInjectOverlay(currentUrl);
  checkAndAttemptCaptchaSolve();

  // In-Browser Assistive Solver for Turnstile and CAPTCHA challenges
  function checkAndAttemptCaptchaSolve() {
    try {
      if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) return;
      chrome.storage.local.get(["ph_auto_solve_captcha"], (stored) => {
        if (stored && stored.ph_auto_solve_captcha === false) return;

        // A. Turnstile detection & auto-click
        const cfFrame = document.querySelector('iframe[src*="challenges.cloudflare.com"], iframe[src*="turnstile"]');
        if (cfFrame) {
          setTimeout(() => {
            try {
              const rect = cfFrame.getBoundingClientRect();
              if (rect.width > 0 && rect.height > 0) {
                cfFrame.focus();
                const clickEvent = new MouseEvent("click", {
                  bubbles: true,
                  cancelable: true,
                  view: window,
                  clientX: rect.left + 32,
                  clientY: rect.top + (rect.height / 2)
                });
                cfFrame.dispatchEvent(clickEvent);
              }
            } catch (e) {}
          }, 800);
        }

        // B. reCAPTCHA anchor detection & auto-click
        const rcAnchor = document.querySelector('.recaptcha-checkbox, #recaptcha-anchor, [role="checkbox"][aria-labelledby*="recaptcha"]');
        if (rcAnchor && rcAnchor.getAttribute("aria-checked") !== "true") {
          setTimeout(() => {
            try { rcAnchor.click(); } catch (e) {}
          }, 600);
        }
      });
    } catch (e) {}
  }

  async function checkAndInjectOverlay(url) {
    try {
      const resp = await backendRequest("/api/v1/extension/quick-price", { query: { url } });
      if (!resp.ok || !resp.data) return;
      // The dashboard's "Open store" asked for this page to be read (fragment #pricehound=<listing id> and/or a request the dashboard bridge stored).
      // It is honoured only for a page that IS a tracked listing with exactly that id (asked of the local backend): a page cannot make the extension read anything else.
      if (resp.data.is_tracked && resp.data.listing_id && await ownerRequested(Number(resp.data.listing_id))) {
        readBecauseOwnerAsked(Number(resp.data.listing_id), resp.data.product_title);
        return;
      }
      // A tracked page the server cannot refresh itself (or that went stale) is refreshed from what THIS browser is showing, at most every 30 minutes.
      if (resp.data.is_tracked && resp.data.needs_browser_refresh) refreshFromThisPage();
      // Opt-in (popup switch): a product page you visit that is not tracked yet is added from what THIS browser shows.
      else if (!resp.data.is_tracked) maybeAutoCapture();
      if (resp.data.is_tracked) showPageNoteIfWanted(resp.data);
    } catch (err) {
      // Backend offline or local server not running — silent exit
    }
  }

  function fragmentListingId() {
    const m = /(?:^#|&)pricehound=(\d{1,12})(?:&|$)/.exec(String((window.location && window.location.hash) || ""));
    return m ? Number(m[1]) : 0;
  }

  // True when the fragment names this listing, or the dashboard bridge stored an unexpired request for it (the entry is consumed).
  function ownerRequested(listingId) {
    return new Promise((resolve) => {
      if (fragmentListingId() === listingId) return resolve(true);
      try {
        chrome.storage.local.get(["ph_open_requests"], (r) => {
          const map = (r && r.ph_open_requests) || {};
          const until = Number(map[listingId]) || 0;
          if (until > Date.now()) {
            delete map[listingId];
            chrome.storage.local.set({ ph_open_requests: map });
            resolve(true);
          } else resolve(false);
        });
      } catch (e) {
        resolve(false);
      }
    });
  }

  // The read note closes with its own cross (hidden on this store for 7 days, like the corner card) and hides itself after 12 seconds.
  const NOTICE_HIDE_MS = 7 * 24 * 3600 * 1000;
  const NOTICE_AUTOHIDE_MS = 12000;

  function showReadNotice(text) {
    try {
      chrome.storage.local.get(["ph_notice_hidden"], (r) => {
        const until = r && r.ph_notice_hidden && r.ph_notice_hidden[window.location.hostname];
        if (until && Number(until) > Date.now()) return;   // closed on this store in the last 7 days
        drawReadNotice(text);
      });
    } catch (e) {
      drawReadNotice(text);   // storage unavailable: the note still shows for this read
    }
  }

  function drawReadNotice(text) {
    try {
      const old = document.getElementById("pricehound-read-notice");
      if (old) old.remove();
      const root = document.createElement("div");
      root.id = "pricehound-read-notice";
      root.style.position = "fixed";
      root.style.bottom = "16px";
      root.style.left = "16px";
      root.style.zIndex = "2147483647";
      root.style.background = "rgba(15, 23, 42, 0.95)";
      root.style.color = "#ffffff";
      root.style.padding = "8px 12px";
      root.style.borderRadius = "10px";
      root.style.fontSize = "12px";
      root.style.fontFamily = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";
      root.style.display = "flex";
      root.style.alignItems = "center";
      root.style.gap = "8px";

      const label = document.createElement("span");
      label.textContent = text;   // text only: never markup

      const close = document.createElement("button");
      close.id = "ph-notice-close";
      close.type = "button";
      close.textContent = "×";
      close.title = "Close note";
      close.setAttribute("aria-label", "Close note");
      close.style.background = "none";
      close.style.border = "none";
      close.style.color = "#cbd5e1";
      close.style.cursor = "pointer";
      close.style.minWidth = "24px";   // hit area of at least 24 px
      close.style.minHeight = "24px";
      close.style.padding = "0";
      close.style.fontSize = "16px";
      close.style.lineHeight = "1";
      close.addEventListener("click", () => {
        rememberNoticeHidden();
        root.remove();
      });

      root.appendChild(label);
      root.appendChild(close);
      document.body.appendChild(root);
      window.setTimeout(() => root.remove(), NOTICE_AUTOHIDE_MS);
    } catch (e) {
      // no notice
    }
  }

  function rememberNoticeHidden() {
    try {
      chrome.storage.local.get(["ph_notice_hidden"], (r) => {
        const hidden = (r && r.ph_notice_hidden) || {};
        hidden[window.location.hostname] = Date.now() + NOTICE_HIDE_MS;
        chrome.storage.local.set({ ph_notice_hidden: hidden });
      });
    } catch (e) {
      // storage unavailable: it just closes for now
    }
  }

  // An ordinary read of the page this browser is showing (nothing is clicked, solved or hidden); a store showing a check stays for the person to handle.
  async function readBecauseOwnerAsked(listingId, titleHint) {
    showReadNotice("PriceHound: reading this page...");
    try {
      if (window.history && window.history.replaceState && (fragmentListingId() || /pricehound-follow=/.test(window.location.hash))) window.history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (e) {
      // keep the address as it is
    }
    // A list of many products (the tracked address was a category page): open the card that is this product, then read ITS page for this listing.
    if (titleHint && !looksLikeProductPage()) {
      const follow = bestCardLink(titleHint);
      if (follow) {
        showReadNotice("PriceHound: this page lists many products; opening the one that matches.");
        try {
          const store = await new Promise((resolve) => chrome.storage.local.get(["ph_follow_requests"], (r) => resolve((r && r.ph_follow_requests) || {})));
          store[Number(listingId)] = Date.now() + 10 * 60 * 1000;      // one-time permission for exactly this listing: a link alone cannot start a read
          await new Promise((resolve) => chrome.storage.local.set({ ph_follow_requests: store }, resolve));
        } catch (e) {
          return;
        }
        window.location.assign(follow + "#pricehound-follow=" + Number(listingId));
        return;
      }
    }
    await waitForPriceSignal(8000);
    try {
      const resp = await backendRequest("/api/v1/extension/ingest", {
        method: "POST",
        body: await pagePayload({ listing_id: Number(listingId) })
      });
      if (ingestSucceeded(resp)) showReadNotice(resp.data && resp.data.reason === "not_purchasable" ? "PriceHound: read. The store says it is out of stock; the row now says so." : "PriceHound: price read. The dashboard row updates by itself.");
      else {
        const why = resp && resp.data && resp.data.reason;
        showReadNotice(why === "variant_changed" ? "PriceHound: this page shows another variant than the tracked one; the stored price was kept."
          : why === "not_product_page" ? "PriceHound: this is not a single product page, or the matching card's page could not be proven to be the tracked product (title, capacity or colour differ). Nothing was stored."
          : why === "no_featured_offer" ? "PriceHound: the store shows no featured offer and no buying-options price could be read."
          : "PriceHound: no price could be read here. If the store shows a check, handle it yourself, then reload.");
      }
    } catch (e) {
      showReadNotice("PriceHound: the local PriceHound server did not answer.");
    }
  }

  // The note appears only when the person switched it on in the popup, only on a page PriceHound already tracks, and not on a store
  // they closed it on in the last 7 days.
  function showPageNoteIfWanted(data) {
    try {
      chrome.storage.local.get(["ph_page_card", "ph_card_hidden"], (r) => {
        if (!r || !r.ph_page_card) return;
        const until = r.ph_card_hidden && r.ph_card_hidden[window.location.hostname];
        if (until && Number(until) > Date.now()) return;
        injectPriceHoundBadge(data);
      });
    } catch (e) {
      // storage unavailable: no note
    }
  }

  // Does this page declare ONE product? Structured data or product meta tags only: a category page or an article never counts, so the
  // opt-in auto-capture cannot send listing pages. (The server applies its own trust gate as well.)
  function looksLikeProductPage() {
    try {
      if (!document.querySelector) return false;
      if (document.querySelector('meta[property="og:type"][content*="product" i], meta[property="product:price:amount"], meta[property="og:price:amount"], [itemprop="price"]')) return true;
      const blocks = document.querySelectorAll ? document.querySelectorAll('script[type="application/ld+json"]') : [];
      for (const block of blocks) {
        if (/"@type"\s*:\s*(?:"(?:Product|ProductGroup|IndividualProduct)"|\[[^\]]*"Product")/.test(block.textContent || "")) return true;
      }
    } catch (e) {
      // markup we cannot inspect: not a product page
    }
    return false;
  }

  // Does the page carry a price signal yet? Client-rendered stores (BJ's, Lazada, Nordstrom, Olive Young) fill in their price, and the
  // structured data that proves it, some seconds after document_idle; reading earlier sends an empty page.
  function hasPriceSignal() {
    try {
      if (!document.querySelector) return false;
      if (document.querySelector('meta[property="product:price:amount"], meta[property="og:price:amount"], [itemprop="price"], [itemprop="offers"]')) return true;
      const blocks = document.querySelectorAll ? document.querySelectorAll('script[type="application/ld+json"]') : [];
      for (const block of blocks) {
        const t = block.textContent || "";
        if (/"@type"\s*:\s*"?(?:Product|ProductGroup|IndividualProduct)/.test(t) && /"(?:price|lowPrice|offers)"/.test(t)) return true;
      }
    } catch (e) {
      // markup we cannot inspect: no signal
    }
    return false;
  }

  // Resolves true as soon as a price signal shows up, false after maxMs (about what the queue waits for a page's own scripts).
  function waitForPriceSignal(maxMs = 5000, stepMs = 500) {
    return new Promise((resolve) => {
      let waited = 0;
      const look = () => {
        if (hasPriceSignal()) return resolve(true);
        if (waited >= maxMs) return resolve(false);
        waited += stepMs;
        setTimeout(look, stepMs);
      };
      look();
    });
  }

  const ingestSucceeded = (resp) => !!(resp && resp.ok && resp.data && resp.data.success);

  // The seen-time is written only after the server confirmed a price, so an empty first read (page not rendered yet) never locks the page out.
  function stampSeen(key, urlKey) {
    try {
      chrome.storage.local.get([key], (result) => {
        const seen = (result && result[key]) || {};
        seen[urlKey] = Date.now();
        chrome.storage.local.set({ [key]: seen });
      });
    } catch (e) {
      // Storage unavailable: skip.
    }
  }

  function maybeAutoCapture() {
    try {
      chrome.storage.local.get(["ph_auto_capture", "ph_auto_at"], async (result) => {
        if (!result || !result.ph_auto_capture) return;
        const urlKey = window.location.origin + window.location.pathname;
        const seen = result.ph_auto_at || {};
        if (Date.now() - (seen[urlKey] || 0) < 6 * 60 * 60 * 1000) return;   // at most once per page every 6 hours (counted from the last SUCCESS)
        if (!hasPriceSignal()) await waitForPriceSignal();   // client-rendered price: give the page its own ~5 s
        if (!looksLikeProductPage()) return;
        try {
          const resp = await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: await pagePayload()
          });
          if (ingestSucceeded(resp)) stampSeen("ph_auto_at", urlKey);
        } catch (e) {
          // Backend offline: try again on a later visit.
        }
      });
    } catch (e) {
      // Storage unavailable: skip.
    }
  }

  function refreshFromThisPage() {
    const key = "ph_refresh_at";
    const urlKey = window.location.origin + window.location.pathname;
    try {
      chrome.storage.local.get([key], async (result) => {
        const seen = (result && result[key]) || {};
        if (Date.now() - (seen[urlKey] || 0) < 10 * 60 * 1000) return;   // counted from the last SUCCESS: a tracked page you open is read at most once per 10 minutes
        await waitForPriceSignal();   // send whatever is there after ~5 s; the server decides
        try {
          const resp = await backendRequest("/api/v1/extension/ingest", {
            method: "POST",
            body: await pagePayload()
          });
          if (ingestSucceeded(resp)) stampSeen(key, urlKey);
        } catch (e) {
          // Backend offline: try again on a later visit.
        }
      });
    } catch (e) {
      // Storage unavailable: skip the silent refresh.
    }
  }

  // The dashboard link comes from the server (FRONTEND_URL). Only a loopback /products/<id> address is accepted; anything else falls back.
  function dashboardLink(data) {
    const id = Number(data && data.product_id) || 0;
    const given = String((data && data.dashboard_url) || "");
    if (/^http:\/\/(?:localhost|127\.0\.0\.1):\d{2,5}\/products\/\d+$/.test(given)) return given;
    return DASHBOARD_URL + "/products/" + encodeURIComponent(id);
  }

  function injectPriceHoundBadge(data) {
    if (document.getElementById("pricehound-overlay-root")) return;

    const root = document.createElement("div");
    root.id = "pricehound-overlay-root";
    root.style.position = "fixed";
    root.style.bottom = "16px";
    root.style.right = "16px";
    root.style.zIndex = "2147483647";
    root.style.fontFamily = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";

    const price = data && data.current_price ? formatMoney(data.current_price, data.currency) : null;
    const seen = data && data.last_seen_at ? `Last read ${ageText(data.last_seen_at)} · ${data.source_label || "PriceHound"}` : "";
    const n = Number(data && data.readings) || 0;
    const readings = n ? `${n} reading${n === 1 ? "" : "s"} so far` : "";
    const low = data && data.low_90d && data.low_90d.price ? formatMoney(data.low_90d.price, data.low_90d.currency) : null;

    const card = document.createElement("div");
    card.style.background = "rgba(15, 23, 42, 0.95)";
    card.style.border = "1px solid rgba(255, 255, 255, 0.15)";
    card.style.borderRadius = "12px";
    card.style.boxShadow = "0 12px 28px -12px rgba(0, 0, 0, 0.55)";
    card.style.color = "#ffffff";
    card.style.padding = "10px 12px";
    card.style.maxWidth = "260px";
    card.style.fontSize = "12px";
    card.style.lineHeight = "1.4";

    card.innerHTML = `
      <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 4px;">
        <span style="font-weight: 700; font-size: 12px; color: #e2e8f0;">PriceHound</span>
        <button id="ph-close-btn" title="Hide this note on this store for 7 days" aria-label="Hide this note on this store for 7 days" style="background: none; border: none; color: #94a3b8; cursor: pointer; font-size: 16px; line-height: 1; padding: 0 2px;">&times;</button>
      </div>
      <div style="font-size: 11px; color: #94a3b8; margin-bottom: 2px;">Saved price for this page</div>
      <div style="font-size: 18px; font-weight: 800; color: #38bdf8; margin-bottom: 4px;">${escapeHtml(price || "—")}</div>
      ${seen ? `<div style="font-size: 11px; color: #94a3b8;">${escapeHtml(seen)}</div>` : ""}
      ${readings ? `<div style="font-size: 11px; color: #94a3b8;">${escapeHtml(readings)}</div>` : ""}
      ${low ? `<div style="font-size: 11px; color: #cbd5e1;">Lowest in 90 days: <strong>${escapeHtml(low)}</strong></div>` : ""}
      <a href="${escapeHtml(dashboardLink(data))}" target="_blank" rel="noopener noreferrer" style="display: inline-block; margin-top: 6px; color: #60a5fa; font-size: 11px;">Open dashboard</a>
    `;
    root.appendChild(card);
    document.body.appendChild(root);

    document.getElementById("ph-close-btn")?.addEventListener("click", () => {
      try {
        chrome.storage.local.get(["ph_card_hidden"], (r) => {
          const hidden = (r && r.ph_card_hidden) || {};
          hidden[window.location.hostname] = Date.now() + 7 * 24 * 3600 * 1000;
          chrome.storage.local.set({ ph_card_hidden: hidden });
        });
      } catch (e) {
        // storage unavailable: it just closes for now
      }
      root.remove();
    });
  }
})();
