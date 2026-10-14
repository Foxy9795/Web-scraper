"use client";

import { useMemo } from "react";
import { ProductItem } from "@/lib/api";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";

/** down = cheaper than at the first reading, up = pricier, flat = unchanged, none = fewer than 2 readings so nothing can be compared yet. */
export type Tone = "down" | "up" | "flat" | "none";

export interface CatalogRow {
  id: number;
  title: string;
  store: string;
  /** The price as shown on the product card (converted when a rate exists, otherwise the listing's own currency). */
  priceText: string;
  price: number;
  /** Change since the first point of the recent price history, in percent (negative = cheaper). 0 when there is no history to compare. */
  pct: number;
  tone: Tone;
  /** Recent prices, oldest first. Empty when the product has no history yet. */
  history: number[];
  isLow: boolean;
  inStock: boolean;
}

/** Points for an SVG polyline that draws `history` inside a w x h box (higher price = higher on the screen). */
export function sparkPoints(history: number[], w: number, h: number, pad = 3): string {
  if (history.length < 2) return "";
  const lo = Math.min(...history);
  const hi = Math.max(...history);
  const span = hi - lo || 1;
  return history
    .map((v, i) => `${(pad + (i * (w - 2 * pad)) / (history.length - 1)).toFixed(1)},${(h - pad - ((v - lo) / span) * (h - 2 * pad)).toFixed(1)}`)
    .join(" ");
}

export const TONE_CLASSES: Record<Tone, string> = {
  down: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-500/30",
  up: "bg-rose-500/15 text-rose-700 dark:text-rose-300 ring-1 ring-rose-500/30",
  flat: "bg-zinc-500/15 text-zinc-700 dark:text-zinc-300 ring-1 ring-zinc-500/25",
  none: "bg-zinc-500/10 text-zinc-700 dark:text-zinc-300 ring-1 ring-zinc-500/20",
};

export const TONE_STROKE: Record<Tone, string> = {
  down: "#10b981",
  up: "#f43f5e",
  flat: "#71717a",
  none: "#71717a",
};

export function changeLabel(pct: number, tone: Tone): string {
  if (tone === "none") return "No history yet";
  if (tone === "flat") return "No change";
  return `${pct < 0 ? "▼" : "▲"} ${Math.abs(pct).toFixed(1)}%`;
}

/**
 * Turns the catalog's products into the rows the layout views draw. Prices are derived exactly as ProductCard derives them, and the change
 * comes from the product's own recent price history. With fewer than 2 readings there is nothing to compare, so it says "No history yet" (the store's stated discount is NOT used: it is the store's claim, not a price movement). Nothing is invented.
 */
export function useCatalogRows(products: ProductItem[]): CatalogRow[] {
  const { currency, convertOrNative } = useCurrency();
  return useMemo(
    () =>
      products.map((p) => {
        const priceIsNative = p.best_price === null || p.best_price === undefined;
        const shown = priceIsNative
          ? convertOrNative(p.native_price ?? 0, p.native_currency || "USD", currency)
          : convertOrNative(p.best_price, p.display_currency || "USD", currency);
        const symbol = getCurrencySymbol(shown.currency);
        const history = (p.price_history_preview || []).filter((n) => Number.isFinite(n) && n > 0);
        const hasHistory = history.length >= 2;
        const pct = hasHistory ? ((history[history.length - 1] - history[0]) / history[0]) * 100 : 0;
        const tone: Tone = !hasHistory ? "none" : pct < -0.05 ? "down" : pct > 0.05 ? "up" : "flat";
        return {
          id: p.id,
          title: p.title,
          store: p.store_name || p.store_domain || "Retailer",
          price: shown.value,
          priceText: shown.value > 0 ? `${symbol}${shown.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "No price yet",
          pct,
          tone,
          history,
          isLow: !!(p.is_lowest_in_90_days || p.is_all_time_low),
          inStock: p.in_stock !== false,
        };
      }),
    [products, currency, convertOrNative],
  );
}
