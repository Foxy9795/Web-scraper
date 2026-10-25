"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useRouter } from "next/navigation";
import { Plus, Check, X, ShieldCheck, Sparkles, Loader2, Flame } from "lucide-react";
import { StoreMark } from "./atoms";
import { useCurrency } from "@/context/CurrencyContext";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { fetchNewArrivals, ArrivalsSweepStatus, NewArrival, scrapeProductUrl, deleteProduct, getOptimizedImageUrl } from "@/lib/api";

const MAX_ITEMS = 6;
const POLL_MS = 60_000;

const publishedAgo = (iso: string, now: number) => {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "recently";
  const s = Math.max(0, Math.floor((now - t) / 1000));
  if (s < 3600) return `${Math.max(1, Math.floor(s / 60))}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 60) return `${Math.floor(s / 86400)}d ago`;
  return `${Math.floor(s / (86400 * 30))} months ago`;
};

/** The store's own price in the store's own currency, with the ISO code (never a bare "$" for AUD or INR). */
function storePrice(amount: number, currency?: string): string {
  const code = (currency || "").toUpperCase().trim();
  if (!/^[A-Z]{3}$/.test(code)) return amount.toFixed(2);
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: code, currencyDisplay: "code" }).format(amount).replace(/ /g, " ");
  } catch {
    return `${code} ${amount.toFixed(2)}`;
  }
}

/** "≈ USD 225.07" when the display currency differs from the store's and a rate exists; null otherwise (never a guessed number). */
function approxIn(amount: number, from: string | undefined, to: string, convert: (a?: number | null, f?: string, t?: string) => number | null): string | null {
  const fromCode = (from || "USD").toUpperCase().trim();
  if (!to || fromCode === to.toUpperCase()) return null;
  const converted = convert(amount, fromCode, to);
  if (converted === null || converted <= 0) return null;
  return `≈ ${storePrice(converted, to)}`;
}

/**
 * New arrivals: products stores published recently that the user is not tracking yet. Every item is read from the store itself
 * (its own catalog and product endpoint): "published" is the store's date, the price is the store's price in the store's currency.
 */
export const ArbitrageStream: React.FC<{
  onOpenTrackModal?: () => void;
  className?: string;
}> = ({ className = "" }) => {
  const { currency: displayCurrency, convertPrice } = useCurrency();
  const [items, setItems] = useState<NewArrival[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [isLoading, setIsLoading] = useState(true);
  const [sweep, setSweep] = useState<ArrivalsSweepStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  // per item address: working (tracking), done (tracked, with the product id so it can be opened or untracked), untracking, error
  const [trackState, setTrackState] = useState<Record<string, { s: "working" | "done" | "untracking" | "error"; id?: number; msg?: string }>>({});
  const busyRef = useRef(false);
  const trackedUrls = useRef<Set<string>>(new Set());

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  const load = useCallback(async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setIsLoading(true);
    try {
      const res = await fetchNewArrivals(MAX_ITEMS);
      setError(null);
      // An item the person tracked stays where it was (so it can still be opened or untracked) even though the feed no longer lists tracked products.
      setItems((prev) => {
        const fresh = res.items.slice(0, MAX_ITEMS);
        const freshUrls = new Set(fresh.map((i) => i.url));
        const kept = prev.map((it, idx) => ({ it, idx })).filter(({ it }) => trackedUrls.current.has(it.url) && !freshUrls.has(it.url));
        const merged = [...fresh];
        kept.forEach(({ it, idx }) => merged.splice(Math.min(idx, merged.length), 0, it));
        return merged;
      });
      setSweep(res.sweep ?? null);
    } catch (e: any) {
      setError(e?.message || "Could not load new arrivals");
    } finally {
      busyRef.current = false;
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [load]);

  useEffect(() => {
    trackedUrls.current = new Set(Object.entries(trackState).filter(([, v]) => v.s === "done" || v.s === "working" || v.s === "untracking").map(([url]) => url));
  }, [trackState]);
  /** Tracks the item (once) and returns its product id. */
  const ensureTracked = async (item: NewArrival): Promise<number | null> => {
    const current = trackState[item.url];
    if (current?.s === "done" && current.id) return current.id;
    if (current?.s === "working" || current?.s === "untracking") return null;
    setTrackState((p) => ({ ...p, [item.url]: { s: "working" } }));
    try {
      const res = await scrapeProductUrl(item.url);
      setTrackState((p) => ({ ...p, [item.url]: { s: "done", id: res.product_id } }));
      return res.product_id as number;
    } catch (e) {
      setTrackState((p) => ({ ...p, [item.url]: { s: "error", msg: e instanceof Error ? e.message : "Could not track this product." } }));
      return null;
    }
  };
  /** The button where "track" was pressed: tracks, and once tracked it untracks. */
  const toggleTrack = async (item: NewArrival, e: React.MouseEvent) => {
    e.stopPropagation();
    const current = trackState[item.url];
    if (current?.s === "done" && current.id) {
      setTrackState((p) => ({ ...p, [item.url]: { s: "untracking", id: current.id } }));
      try {
        await deleteProduct(current.id);
        setTrackState((p) => {
          const next = { ...p };
          delete next[item.url];
          return next;
        });
      } catch {
        setTrackState((p) => ({ ...p, [item.url]: { s: "done", id: current.id } }));
      }
      return;
    }
    await ensureTracked(item);
  };
  /** Opens the product inside PriceHound (tracking it first when it is not tracked yet). */
  const openHere = async (item: NewArrival, e: React.MouseEvent) => {
    e.stopPropagation();
    const id = await ensureTracked(item);
    if (id) router.push(`/products/${id}`);
  };

  return (
    <div
      className={`flex flex-col justify-between rounded-[28px] border border-[var(--border)] bg-[var(--surface)] p-5 shadow-xl ${className}`}
      data-testid="arbitrage-stream-card"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5 border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <span className="font-display text-sm font-bold uppercase tracking-[0.14em] text-[var(--foreground)]">New Arrivals</span>
          </div>
          <span className="text-[11px] text-slate-400 font-mono text-right break-words min-w-0" title="Every registered store is read about once a day; everything found is saved">
            {sweep ? `${sweep.products_saved.toLocaleString()} products saved · ${sweep.with_catalog} of ${sweep.stores_known} stores have an open catalog` : ""}
          </span>
        </div>
        <p className="mt-2 text-[11px] text-slate-400">The six best finds across the stores: biggest discounts against the store&apos;s own was-price, price drops we saw, and items that are selling out. Not tracked yet.</p>

        {isLoading && items.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center gap-2 text-zinc-400 text-xs">
            <Loader2 className="w-5 h-5 animate-spin text-emerald-400" />
            <span>Loading...</span>
          </div>
        ) : items.length > 0 ? (
          <ul className="mt-3 space-y-2.5">
            <AnimatePresence initial={false}>
              {items.map((item) => {
                const state = trackState[item.url]?.s;
                const domainKey = item.store_domain.split(".")[0];
                return (
                  <motion.li
                    key={item.url}
                    layout
                    initial={{ opacity: 0, y: -12 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, x: 20 }}
                    transition={{ type: "spring", stiffness: 350, damping: 28 }}
                    className="group flex items-center gap-3 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-2.5 pr-3 hover:border-white/15 hover:bg-white/[0.05]"
                  >
                    <div className="h-12 w-12 min-w-[48px] shrink-0 overflow-hidden rounded-xl bg-white/[0.04] border border-white/5 p-1.5 flex items-center justify-center">
                      {item.image_url ? (
                        <img
                          src={getOptimizedImageUrl(item.image_url, true, 160)}
                          alt={item.title}
                          className="h-full w-full object-contain"
                          onError={(e) => {
                            (e.target as HTMLElement).style.display = "none";
                          }}
                        />
                      ) : (
                        <div className="text-[10px] text-zinc-500 font-mono">IMG</div>
                      )}
                    </div>

                    <a href={cleanStoreUrl(item.url) || undefined} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                        <StoreMark id={domainKey} size={15} />
                        <span className="font-medium truncate max-w-[120px]">{item.store_domain}</span>
                        <span className="text-slate-600">·</span>
                        <span className="text-slate-400 font-mono text-[10px]">{item.published_at ? `published ${publishedAgo(item.published_at, now)}` : "new to our sweep"}</span>
                      </div>
                      <p className="mt-0.5 truncate text-xs font-semibold text-[var(--foreground)] group-hover:text-[var(--accent)] transition-colors">{item.title}</p>
                      <div className="mt-1 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <span className="text-xs font-extrabold text-emerald-300 tabular-nums">{storePrice(item.price, item.currency)}</span>
                        {item.in_stock !== false && item.original_price && item.original_price > item.price && (
                          <span className="text-[10px] text-slate-500 line-through tabular-nums">{storePrice(item.original_price, item.currency)}</span>
                        )}
                        {approxIn(item.price, item.currency, displayCurrency, convertPrice) && (
                          <span className="text-[10px] text-slate-500 tabular-nums" title="Converted at an approximate exchange rate; the store's own price is the one on the left">
                            {approxIn(item.price, item.currency, displayCurrency, convertPrice)}
                          </span>
                        )}
                        {item.in_stock === false && <span className="text-[10px] text-rose-300">out of stock</span>}
                      </div>
                      {trackState[item.url]?.s === "error" && (
                        <p className="mt-1 text-[10px] leading-snug text-rose-300" role="alert">{(trackState[item.url]?.msg ?? "Could not track this product.").slice(0, 400)}</p>
                      )}
                      {item.reason && (
                        <p className="mt-1 flex items-center gap-1 text-[10px] font-semibold text-amber-400"><Flame className="h-3 w-3" />{item.reason}</p>
                      )}
                    </a>

                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        onClick={(e) => void openHere(item, e)}
                        disabled={state === "working" || state === "untracking"}
                        className="h-8 rounded-xl border border-white/10 bg-white/5 px-2.5 text-[11px] font-semibold text-[var(--foreground)] transition-all hover:border-white/30 hover:bg-white/10 disabled:opacity-50"
                        title="Open this product here in PriceHound (it is tracked first if it is not yet)"
                      >
                        Open
                      </button>
                      <button
                        type="button"
                        onClick={(e) => void toggleTrack(item, e)}
                        disabled={state === "working" || state === "untracking"}
                        aria-label={state === "done" ? "Tracked: press to untrack" : "Track this product"}
                        className={`group/track flex h-8 w-8 items-center justify-center rounded-xl border transition-all ${
                          state === "done"
                            ? "border-emerald-400 bg-emerald-400 text-black hover:border-rose-400 hover:bg-rose-500 hover:text-white"
                            : state === "error"
                            ? "border-rose-400/60 bg-rose-500/10 text-rose-300"
                            : "border-white/10 bg-white/5 text-slate-300 hover:border-white/30 hover:bg-white/10 hover:text-white"
                        }`}
                        title={state === "done" ? "Tracked. Press to untrack" : state === "error" ? "Could not track, try again" : "Track this product"}
                      >
                        {state === "working" || state === "untracking" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : state === "done" ? (
                          <>
                            <Check className="h-3.5 w-3.5 group-hover/track:hidden" />
                            <X className="hidden h-3.5 w-3.5 group-hover/track:block" />
                          </>
                        ) : (
                          <Plus className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        ) : (
          <div className="py-8 text-center text-zinc-500 text-xs">{error ? error : sweep && sweep.stores_checked > 0 ? "No good finds right now. The sweep keeps reading stores every minute." : "The sweep is still reading the stores. The best finds appear here within a few minutes of the backend starting."}</div>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5 text-emerald-400 font-medium">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>The store&apos;s own price and currency</span>
        </span>
        <span className="text-slate-400 font-mono text-[10px]">stores are re-read daily</span>
      </div>
    </div>
  );
};
