import type { ProductDetail, StoreListing } from "@/lib/api";
import type { ShownAmount } from "@/context/CurrencyContext";
import { assessHistory, changeBetween, percentBelowList, parseReadingTime, type HistoryEvidence } from "@/lib/priceEvidence";

export type StockState = "in_stock" | "out_of_stock" | "unknown";

export interface ListingRow {
  listing: StoreListing;
  /** The price in the display currency when a rate exists, otherwise in its own currency; null when no price has been read. */
  price: ShownAmount | null;
  /** The store's own list price (shown in the same currency as `price`), only when it is above the price. */
  listPrice: ShownAmount | null;
  /** Percent below the store's list price (the store's claim, not a verdict). */
  belowListPct: number | null;
  stock: StockState;
  /** How much more than the cheapest in-stock price this row costs. Only when both are in the same currency. */
  extra: { amount: number; pct: number } | null;
  checkedAt: Date | null;
}

export type PriceFn = (amount?: number | null, from?: string, to?: string) => number | null;
export type ShowFn = (amount?: number | null, from?: string, to?: string) => ShownAmount;

export function stockOf(l: StoreListing): StockState {
  if (l.stock_status === "in_stock" || l.stock_status === "out_of_stock") return l.stock_status;
  if (l.stock_status === "unknown") return "unknown";
  return l.in_stock ? "in_stock" : "out_of_stock";
}

export interface DetailModel {
  rows: ListingRow[];
  /** The cheapest listing that is not out of stock and has a price we can compare; null when there is none. */
  best: ListingRow | null;
  /** Why there is no single best price (prices in currencies that cannot be compared, nothing priced, everything out of stock), else null. */
  noBestReason: string | null;
  evidence: HistoryEvidence;
  /** Change from the first to the last reading of the best listing's history, in percent (negative = cheaper). Null when it cannot be said. */
  change: number | null;
  /** The same store's earlier price, shown beside the change. */
  firstPrice: number | null;
  /** The chosen listing's readings, oldest first, in the best listing's currency (readings that cannot be converted are left out). */
  series: number[];
  /** The store whose readings the history, change and series come from, when that is NOT the store the price above is from (else null). */
  historyFromOtherStore: string | null;
  everythingOutOfStock: boolean;
}

export function buildDetailModel(product: ProductDetail, currency: string, convertPrice: PriceFn, convertOrNative: ShowFn): DetailModel {
  const rows: ListingRow[] = product.listings.map((l) => {
    const native = l.native_price ?? l.converted_price ?? 0;
    const nativeCur = l.native_currency || "USD";
    const hasPrice = native > 0;
    const price = hasPrice ? convertOrNative(native, nativeCur, currency) : null;
    const nativeList = l.native_original_price ?? l.converted_original_price ?? 0;
    const listShown = nativeList > native && hasPrice ? convertOrNative(nativeList, nativeCur, currency) : null;
    return {
      listing: l,
      price,
      listPrice: listShown && price && listShown.currency === price.currency ? listShown : null,
      belowListPct: hasPrice ? percentBelowList(native, nativeList) : null,
      stock: stockOf(l),
      extra: null,
      checkedAt: parseReadingTime(l.last_scraped_at),
    };
  });

  // Cheapest comparable in-stock price
  const candidates = rows.filter((r) => r.price && r.stock !== "out_of_stock");
  const converted = candidates.filter((r) => r.price!.converted);
  let best: ListingRow | null = null;
  let noBestReason: string | null = null;
  if (converted.length > 0) {
    best = converted.reduce((a, b) => (b.price!.value < a.price!.value ? b : a));
  } else if (candidates.length > 0) {
    const currencies = new Set(candidates.map((r) => r.price!.currency));
    if (currencies.size === 1) best = candidates.reduce((a, b) => (b.price!.value < a.price!.value ? b : a));
    else noBestReason = "These stores price in currencies PriceHound has no exchange rate for, so their prices cannot be put in order.";
  }
  const everythingOutOfStock = rows.length > 0 && rows.every((r) => r.stock === "out_of_stock");
  if (!best && !noBestReason) {
    if (rows.every((r) => !r.price)) noBestReason = "No store has returned a price for this product yet.";
    else if (everythingOutOfStock) noBestReason = "Every store lists this product as out of stock.";
    else noBestReason = "No in-stock price to compare yet.";
  }

  if (best) {
    for (const r of rows) {
      if (r === best || !r.price || r.stock === "out_of_stock" || r.price.currency !== best.price!.currency) continue;
      const amount = r.price.value - best.price!.value;
      if (amount > 0.004) r.extra = { amount, pct: (amount / best.price!.value) * 100 };
    }
  }

  // History evidence and change are about the listing the visitor is shown (the best one), or the busiest listing when there is none.
  const byListing = new Map<number, typeof product.price_history>();
  for (const h of product.price_history) {
    const arr = byListing.get(h.listing_id) ?? [];
    arr.push(h);
    byListing.set(h.listing_id, arr);
  }
  let chosen: typeof product.price_history = [];
  let chosenListingId: number | null = null;
  if (best && byListing.has(best.listing.id)) {
    chosen = byListing.get(best.listing.id)!;
    chosenListingId = best.listing.id;
  } else {
    for (const [lid, arr] of byListing.entries()) {
      if (arr.length > chosen.length) {
        chosen = arr;
        chosenListingId = lid;
      }
    }
  }
  const chosenListing = chosenListingId !== null ? product.listings.find((l) => l.id === chosenListingId) : undefined;
  const historyFromOtherStore = chosenListing && (!best || chosenListing.id !== best.listing.id) ? chosenListing.store_name : null;

  const evidence = assessHistory(chosen.map((h) => h.recorded_at));
  const ordered = chosen
    .map((h) => ({ h, t: parseReadingTime(h.recorded_at) }))
    .filter((x): x is { h: (typeof chosen)[number]; t: Date } => x.t !== null)
    .sort((a, b) => a.t.getTime() - b.t.getTime());
  let change: number | null = null;
  let firstPrice: number | null = null;
  if (ordered.length >= 2) {
    const cur = best?.price?.currency ?? currency;
    const a = convertPrice(ordered[0].h.price, ordered[0].h.currency || "USD", cur);
    const z = convertPrice(ordered[ordered.length - 1].h.price, ordered[ordered.length - 1].h.currency || "USD", cur);
    change = changeBetween(a, z);
    firstPrice = a;
  }

  const target = best?.price?.currency ?? currency;
  const series: number[] = [];
  for (const x of ordered) {
    const v = convertPrice(x.h.price, x.h.currency || "USD", target);
    if (v !== null && v > 0) series.push(v);
  }

  // Order: available first, priced before unpriced, comparable (converted) prices before own-currency ones, then cheapest.
  rows.sort((a, b) => {
    const rank = (r: ListingRow) => (r.stock === "out_of_stock" ? 1 : 0);
    if (rank(a) !== rank(b)) return rank(a) - rank(b);
    if (!!a.price !== !!b.price) return a.price ? -1 : 1;
    if (a.price && b.price) {
      if (a.price.converted !== b.price.converted) return a.price.converted ? -1 : 1;
      if (a.price.currency === b.price.currency) return a.price.value - b.price.value;
    }
    return 0;
  });

  return { rows, best, noBestReason, evidence, change, firstPrice, series, historyFromOtherStore, everythingOutOfStock };
}
