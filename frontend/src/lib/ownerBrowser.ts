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

/** `url` with the marker fragment; an address that cannot be parsed (or is not http/https) is returned unchanged. */
export function markerHref(url: string, listingId: number): string {
  if (!url || !Number.isInteger(listingId) || listingId <= 0) return url;
  try {
    const u = new URL(url);
    if (u.protocol !== "http:" && u.protocol !== "https:") return url;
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
