/**
 * What a retailer row of the matrix may claim about itself: how old its reading is, why a store could not be read, and whether the owner's own browser
 * (the PriceHound extension) could read it. Pure functions (no React, no imports) so they are unit-tested in tests/listing_status.test.mjs.
 */

export interface StatusListing {
  id: number;
  last_scraped_at?: string | null;
  scrape_error?: string | null;
  in_stock?: boolean | null;
  availability_detail?: string | null;
  price_unverified?: boolean;
  price_source?: string | null;
  ships_to_location?: boolean | null;
  native_price?: number | null;
  converted_price?: number | null;
  variant_status?: string | null;
  variant_note?: string | null;
}

/** A reading older than this no longer looks current (the default refresh cadence is daily; the extension's "due" list uses the same 24 h). */
export const STALE_HOURS = 24;
/** A row this much older than the newest read of the same product was not part of the latest run. */
export const LAG_HOURS = 6;

export type FailureCode =
  | "blocked"
  | "not_sold_here"
  | "out_of_stock"
  | "not_shippable"
  | "variant_unconfirmed"
  | "variant_changed"
  | "price_held"
  | "unverified_source"
  | "price_not_found"
  | "different_product"
  | "unreadable";

export interface FailureReason {
  code: FailureCode;
  /** The short label shown on the row. */
  label: string;
  /** The store's / server's own words, shown as a tooltip. */
  detail?: string;
}

const readTime = (l: StatusListing): number | null => {
  const t = l.last_scraped_at ? Date.parse(l.last_scraped_at) : NaN;
  return Number.isFinite(t) ? t : null;
};

export function newestRead(listings: StatusListing[]): number | null {
  let newest: number | null = null;
  for (const l of listings) {
    const t = readTime(l);
    if (t !== null && (newest === null || t > newest)) newest = t;
  }
  return newest;
}

/**
 * May this row be named the cheapest ("Cheapest in stock now" in the hero, LOWEST PRICE in the table)? In stock, a verified price, no failed latest read,
 * a current reading, stock data that agrees with itself, a new copy and a price. The hero and the table both use THIS, so they can never name different stores.
 */
export function isBestCandidate(l: StatusListing & { in_stock?: boolean | null; price_unverified?: boolean | null; availability_detail?: string | null; condition?: string | null; converted_price?: number | null }, now: number, newest: number | null): boolean {
  const used = !!l.condition && l.condition !== "new";
  const stockNotStated = String((l as { stock_status?: string | null }).stock_status || "").toLowerCase() === "unknown";      // "cheapest IN STOCK" needs stock the page actually stated
  return l.in_stock !== false && !stockNotStated && l.availability_detail !== "third_party_only" && !l.price_unverified && !(l.scrape_error || "").trim() && !isStale(l, now, newest) && l.availability_detail !== "conflicting" && !used && (l.converted_price ?? 0) > 0;
}

/** Older than the refresh interval, or well behind the newest read of the product (it missed the latest run). A row never read is stale too. */
export function isStale(l: StatusListing, now: number, newest: number | null = null, staleHours = STALE_HOURS): boolean {
  const t = readTime(l);
  if (t === null) return true;
  if (now - t > staleHours * 3600_000) return true;
  return newest !== null && newest - t > LAG_HOURS * 3600_000;
}

const BLOCKED = /\b(403|429|blocked|block|captcha|challenge|denied|robot|bot[- ]detect|forbidden|did not answer|timed out|timeout|unreachable|access|cloudflare|verify you are human|owner browser)\b/i;
const NOT_SOLD = /(not (sold|available|offered)[^.]*(country|region|market|here)|does not ship|no longer (ships|sold)|geo[- ]?(block|restrict))/i;

/** Why this row has no current reading, in the words the owner asked for. null = nothing to explain (a normal current reading). */
export function failureReason(l: StatusListing): FailureReason | null {
  const err = (l.scrape_error || "").trim();
  if (l.ships_to_location === false) return { code: "not_shippable", label: "Location not shippable", detail: "The store says it cannot deliver to the location it was read for." };
  if (/variant changed/i.test(err)) return { code: "variant_changed", label: "Variant changed: price kept", detail: l.variant_note || err };
  if (l.variant_status === "unconfirmed") return { code: "variant_unconfirmed", label: "Variant unconfirmed", detail: l.variant_note || "The page no longer states the colour or size this listing was tracked with." };
  if (err) {
    // The server's codes are written like MISSING_DOM_SELECTOR;  does not split on "_", so they are read as words.
    const words = err.replace(/_/g, " ");
    if (/implausible|held for confirmation/i.test(err)) return { code: "price_held", label: "Price change held", detail: err };
    if (/unverified source/i.test(words)) return { code: "unverified_source", label: "Only an unverified source answered", detail: err };
    if (NOT_SOLD.test(words) && !BLOCKED.test(words)) return { code: "not_sold_here", label: "Not sold in this country", detail: err };
    if (/identity mismatch/i.test(words)) return { code: "different_product", label: "Page no longer shows this product", detail: "The store's page now answers with a different product, so its price was not used. Open the store page to check the address." };
    if (/missing dom selector|no price|price not found|selector/i.test(words)) return { code: "price_not_found", label: "Price not found on the page", detail: "The page was reached but its price could not be found (the store may have changed its layout, or it shows the price only after a script runs). Open the store page to read it in your own browser." };
    if (BLOCKED.test(words) || /http non 200|http \d{3}/i.test(words)) return { code: "blocked", label: "Blocked: needs your browser", detail: err };
    return { code: "unreadable", label: "Could not be read", detail: `The last read failed: ${err}` };
  }
  if (l.availability_detail === "third_party_only") return { code: "not_sold_here", label: "Not sold by this store", detail: "Only third-party sellers offer it here." };
  if (l.in_stock === false) return { code: "out_of_stock", label: "Out of stock" };
  return null;
}

/** Should a click on "Open store" ask the PriceHound extension to read that page in the owner's own browser? */
export function needsOwnerBrowser(l: StatusListing, now: number = Date.now(), newest: number | null = null): boolean {
  if ((l.scrape_error || "").trim()) return true;
  if (l.price_unverified || l.price_source === "SEARCH_CARD" || l.price_source === "THIRD_PARTY_READER") return true;
  if (l.in_stock === false || l.availability_detail) return true;
  if ((l.native_price ?? l.converted_price ?? 0) <= 0) return true;
  return isStale(l, now, newest);
}

/** 0 = current and buyable, 1 = current but unavailable (out of stock, pre-order...), 2 = stale, 3 = failed / no price: the matrix lists them in that order and keeps the incoming (price) order inside each group. */
export function rowRank(l: StatusListing, now: number, newest: number | null): number {
  const failed = !!(l.scrape_error || "").trim() || (l.native_price ?? l.converted_price ?? 0) <= 0;
  if (failed) return 3;
  if (isStale(l, now, newest)) return 2;
  if (l.in_stock === false || !!l.availability_detail && l.availability_detail !== "conflicting") return 1; // a store that cannot sell it right now never ranks above one that can
  return String((l as { stock_status?: string | null }).stock_status || "").toLowerCase() === "unknown" ? 0.5 : 0; // stock not stated: after the stores that confirmed stock, before the unavailable ones
}

export function sortFreshFirst<T extends StatusListing>(listings: T[], now: number = Date.now()): T[] {
  const newest = newestRead(listings);
  return listings
    .map((l, i) => ({ l, i, r: rowRank(l, now, newest) }))
    .sort((a, b) => a.r - b.r || a.i - b.i)
    .map((x) => x.l);
}

/** "22 Oct, 14:05 · 3 h ago" or "never read". */
export function lastReadLabel(iso: string | null | undefined, now: number = Date.now(), locale?: string): string {
  const t = iso ? Date.parse(iso) : NaN;
  if (!Number.isFinite(t)) return "never read";
  const date = new Date(t).toLocaleString(locale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const mins = Math.max(0, Math.round((now - t) / 60000));
  const ago = mins < 2 ? "just now" : mins < 120 ? `${mins} min ago` : mins < 48 * 60 ? `${Math.round(mins / 60)} h ago` : `${Math.round(mins / 1440)} days ago`;
  return `${date} · ${ago}`;
}

export function retailerCount(n: number, kind: "Live" | "Registered"): string {
  return `${n} ${kind} Retailer${n === 1 ? "" : "s"}`;
}
