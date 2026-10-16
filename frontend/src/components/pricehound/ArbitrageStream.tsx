"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Plus, Check, ShieldCheck, Sparkles, Loader2, RefreshCw } from "lucide-react";
import { StoreMark } from "./atoms";
import { useCurrency } from "@/context/CurrencyContext";
import { fetchNewArrivals, NewArrival, scrapeProductUrl, getOptimizedImageUrl } from "@/lib/api";

const MAX_ITEMS = 6;
const POLL_MS = 120_000;

const publishedAgo = (iso: string, now: number) => {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "recently";
  const s = Math.max(0, Math.floor((now - t) / 1000));
  if (s < 3600) return `${Math.max(1, Math.floor(s / 60))}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

/**
 * New arrivals: products stores published recently that the user is not tracking yet. Every item is read from the store itself
 * (its own catalog and product endpoint): "published" is the store's date, the price is the store's price in the store's currency.
 */
export const ArbitrageStream: React.FC<{
  onOpenTrackModal?: () => void;
  className?: string;
}> = ({ className = "" }) => {
  const { formatPrice } = useCurrency();
  const [items, setItems] = useState<NewArrival[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [trackState, setTrackState] = useState<Record<string, "working" | "done" | "error">>({});
  const seenRef = useRef<string[]>([]);
  const busyRef = useRef(false);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  const load = useCallback(async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setIsLoading(true);
    try {
      const res = await fetchNewArrivals(seenRef.current, 4);
      setError(null);
      if (res.items.length > 0) {
        seenRef.current = [...seenRef.current, ...res.items.map((i) => i.url)];
        setItems((prev) => [...res.items, ...prev].slice(0, MAX_ITEMS));
      }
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

  const track = async (item: NewArrival, e: React.MouseEvent) => {
    e.stopPropagation();
    if (trackState[item.url] === "working" || trackState[item.url] === "done") return;
    setTrackState((p) => ({ ...p, [item.url]: "working" }));
    try {
      await scrapeProductUrl(item.url);
      setTrackState((p) => ({ ...p, [item.url]: "done" }));
    } catch {
      setTrackState((p) => ({ ...p, [item.url]: "error" }));
    }
  };

  return (
    <div
      className={`flex flex-col justify-between rounded-[28px] border border-[var(--border)] bg-[var(--surface)] p-5 shadow-xl ${className}`}
      data-testid="arbitrage-stream-card"
    >
      <div>
        <div className="flex items-center justify-between pb-3.5 border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <span className="font-display text-sm font-bold uppercase tracking-[0.14em] text-white">New Arrivals</span>
          </div>
          <button
            type="button"
            onClick={() => load()}
            title="Look for more new products"
            className="flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2.5 py-1 text-[11px] font-semibold text-slate-300 border border-white/[0.08] hover:bg-white/10"
          >
            <RefreshCw className={`h-3 w-3 text-amber-400 ${isLoading ? "animate-spin" : ""}`} />
            <span>Find more</span>
          </button>
        </div>
        <p className="mt-2 text-[11px] text-slate-400">Recently published by the stores themselves, not tracked yet.</p>

        {isLoading && items.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center gap-2 text-zinc-400 text-xs">
            <Loader2 className="w-5 h-5 animate-spin text-emerald-400" />
            <span>Reading the stores&apos; newest products (the first load can take up to a minute)...</span>
          </div>
        ) : items.length > 0 ? (
          <ul className="mt-3 space-y-2.5">
            <AnimatePresence initial={false}>
              {items.map((item) => {
                const state = trackState[item.url];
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
                          src={getOptimizedImageUrl(item.image_url, true)}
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

                    <a href={item.url} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                        <StoreMark id={domainKey} size={15} />
                        <span className="font-medium truncate max-w-[120px]">{item.store_domain}</span>
                        <span className="text-slate-600">·</span>
                        <span className="text-slate-400 font-mono text-[10px]">published {publishedAgo(item.published_at, now)}</span>
                      </div>
                      <p className="mt-0.5 truncate text-xs font-semibold text-white group-hover:text-amber-200 transition-colors">{item.title}</p>
                      <div className="mt-1 flex items-baseline gap-2">
                        <span className="text-xs font-extrabold text-emerald-300 tabular-nums">{formatPrice(item.price, item.currency)}</span>
                        {item.original_price && item.original_price > item.price && (
                          <span className="text-[10px] text-slate-500 line-through tabular-nums">{formatPrice(item.original_price, item.currency)}</span>
                        )}
                        {item.in_stock === false && <span className="text-[10px] text-rose-300">out of stock</span>}
                      </div>
                    </a>

                    <button
                      type="button"
                      onClick={(e) => track(item, e)}
                      disabled={state === "working" || state === "done"}
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border transition-all ${
                        state === "done"
                          ? "border-emerald-400 bg-emerald-400 text-black"
                          : state === "error"
                          ? "border-rose-400/60 bg-rose-500/10 text-rose-300"
                          : "border-white/10 bg-white/5 text-slate-300 hover:border-white/30 hover:bg-white/10 hover:text-white"
                      }`}
                      title={state === "done" ? "Tracking" : state === "error" ? "Could not track, try again" : "Track this product"}
                    >
                      {state === "working" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : state === "done" ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                    </button>
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        ) : (
          <div className="py-8 text-center text-zinc-500 text-xs">{error ? error : "No new untracked products found right now. Try again in a few minutes."}</div>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5 text-emerald-400 font-medium">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>Price read from the store</span>
        </span>
        <span className="text-slate-400 font-mono text-[10px]">refreshes every 2 min</span>
      </div>
    </div>
  );
};
