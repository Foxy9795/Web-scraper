/**
 * "Open store" that also asks the PriceHound browser extension to read that page in the owner's OWN browser (an ordinary page read, nothing is solved or bypassed).
 *
 * Two hints reach the extension, neither carries personal data and neither is trusted by itself:
 *   1. the opened address gets the fragment  #pricehound=<listing id>  (fragments are never sent to the store);
 *   2. window.postMessage to the extension's bridge on this dashboard (only present when the extension is installed), which remembers the listing id for 10 minutes.
 * The extension acts only when the page it is on is a tracked listing whose id (asked of the local backend) equals the hint: an arbitrary page cannot make it read anything else.
 */
export const OWNER_MARK = "pricehound";
export const REQUEST_TYPE = "PRICEHOUND_OPEN_REQUEST";
export const PING_TYPE = "PRICEHOUND_PING";
export const PONG_TYPE = "PRICEHOUND_PONG";
export const ACK_TYPE = "PRICEHOUND_OPEN_ACK";

/** Storefront currency hints for stores that support a currency query parameter (e.g. Amazon) */
function applyCurrencyHint(u: URL): void {
  const host = u.hostname.toLowerCase();
  if (host.includes("amazon.co.uk") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "GBP");
  } else if ((host.includes("amazon.de") || host.includes("amazon.it") || host.includes("amazon.fr") || host.includes("amazon.es") || host.includes("amazon.nl")) && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "EUR");
  } else if (host.includes("amazon.com.au") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "AUD");
  } else if (host.includes("amazon.com.br") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "BRL");
  } else if (host.includes("amazon.ca") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "CAD");
  } else if (host.includes("amazon.co.jp") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "JPY");
  } else if (host.includes("amazon.in") && !u.searchParams.has("currency")) {
    u.searchParams.set("currency", "INR");
  }
}

/** `url` with the marker fragment; an address that cannot be parsed (or is not http/https) is returned unchanged. */
export function markerHref(url: string, listingId: number): string {
  if (!url || !Number.isInteger(listingId) || listingId <= 0) return url;
  try {
    const u = new URL(url);
    if (u.protocol !== "http:" && u.protocol !== "https:") return url;
    applyCurrencyHint(u);
    u.hash = `${OWNER_MARK}=${listingId}`;
    return u.toString();
  } catch {
    return url;
  }
}

/** Waits for one reply of `answerType` from the extension bridge; resolves false after `timeoutMs` (extension not installed, or this origin is not covered). */
function askBridge(message: Record<string, unknown>, answerType: string, timeoutMs: number): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  return new Promise((resolve) => {
    let done = false;
    const finish = (ok: boolean) => {
      if (done) return;
      done = true;
      window.removeEventListener("message", onMessage);
      clearTimeout(timer);
      resolve(ok);
    };
    const onMessage = (ev: MessageEvent) => {
      if (ev.source !== window || ev.origin !== window.location.origin) return;
      const d = ev.data as { type?: string; listingId?: number } | null;
      if (d && d.type === answerType && (answerType !== ACK_TYPE || d.listingId === message.listingId)) finish(true);
    };
    const timer = setTimeout(() => finish(false), timeoutMs);
    window.addEventListener("message", onMessage);
    window.postMessage(message, window.location.origin);
  });
}

export function detectExtension(timeoutMs = 700): Promise<boolean> {
  return askBridge({ type: PING_TYPE }, PONG_TYPE, timeoutMs);
}

/** Tells the extension "the owner is about to open listing N"; resolves true when the extension acknowledged (it is installed and covers this dashboard). */
export function requestOwnerRead(listingId: number): Promise<boolean> {
  if (!Number.isInteger(listingId) || listingId <= 0) return Promise.resolve(false);
  return askBridge({ type: REQUEST_TYPE, listingId }, ACK_TYPE, 900);
}

export type ExtensionRun = { source: "auto" | "manual"; startedAt: string | null; finishedAt: string | null; total: number; rowsRead: number; rowsFailed: number; failures: { host: string; reason: string }[] };
export type ExtensionStatus = { lastRun: ExtensionRun | null; autoEveryMinutes: number | null; nextAutoRunAt: string | null };

/** What the extension says about its refresh runs (values only); null when it is not installed or does not answer within the time. */
export function requestExtensionStatus(timeoutMs = 900): Promise<ExtensionStatus | null> {
  if (typeof window === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    let done = false;
    const finish = (v: ExtensionStatus | null) => {
      if (done) return;
      done = true;
      window.removeEventListener("message", onMessage);
      clearTimeout(timer);
      resolve(v);
    };
    const onMessage = (ev: MessageEvent) => {
      if (ev.source !== window || ev.origin !== window.location.origin) return;
      const d = ev.data as { type?: string; lastRun?: ExtensionRun | null; autoEveryMinutes?: number | null; nextAutoRunAt?: string | null } | null;
      if (d && d.type === "PRICEHOUND_STATUS_REPLY") finish({ lastRun: d.lastRun ?? null, autoEveryMinutes: d.autoEveryMinutes ?? null, nextAutoRunAt: d.nextAutoRunAt ?? null });
    };
    const timer = setTimeout(() => finish(null), timeoutMs);
    window.addEventListener("message", onMessage);
    window.postMessage({ type: "PRICEHOUND_STATUS_REQUEST" }, window.location.origin);
  });
}

/** Asks the extension to start its refresh queue now (the same run its popup starts); false when it is not installed, does not answer, or could not start. */
export function requestExtensionRun(timeoutMs = 2500): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  return new Promise((resolve) => {
    let done = false;
    const finish = (ok: boolean) => {
      if (done) return;
      done = true;
      window.removeEventListener("message", onMessage);
      clearTimeout(timer);
      resolve(ok);
    };
    const onMessage = (ev: MessageEvent) => {
      if (ev.source !== window || ev.origin !== window.location.origin) return;
      const d = ev.data as { type?: string; started?: boolean } | null;
      if (d && d.type === "PRICEHOUND_RUN_REPLY") finish(!!d.started);
    };
    const timer = setTimeout(() => finish(false), timeoutMs);
    window.addEventListener("message", onMessage);
    window.postMessage({ type: "PRICEHOUND_RUN_REQUEST" }, window.location.origin);
  });
}

export const MIN_EXTENSION_VERSION = "6.6.2";

/** Is an extension installed and listening on this page? Resolves { version } (null when an older extension does not say) or null when nothing answers. */
export function pingExtension(timeoutMs = 900): Promise<{ version: string | null } | null> {
  if (typeof window === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    let done = false;
    const finish = (v: { version: string | null } | null) => {
      if (done) return;
      done = true;
      window.removeEventListener("message", onMessage);
      clearTimeout(timer);
      resolve(v);
    };
    const onMessage = (ev: MessageEvent) => {
      if (ev.source !== window || ev.origin !== window.location.origin) return;
      const d = ev.data as { type?: string; version?: unknown } | null;
      if (d && d.type === "PRICEHOUND_PONG") finish({ version: typeof d.version === "string" ? d.version : null });
    };
    const timer = setTimeout(() => finish(null), timeoutMs);
    window.addEventListener("message", onMessage);
    window.postMessage({ type: "PRICEHOUND_PING" }, window.location.origin);
  });
}

/** True when version `a` is older than `b` (dotted numbers); an unknown version counts as older. */
export function versionOlder(a: string | null, b: string): boolean {
  if (!a) return true;
  const x = a.split(".").map((n) => parseInt(n, 10) || 0);
  const y = b.split(".").map((n) => parseInt(n, 10) || 0);
  for (let i = 0; i < 3; i++) {
    if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) < (y[i] ?? 0);
  }
  return false;
}
