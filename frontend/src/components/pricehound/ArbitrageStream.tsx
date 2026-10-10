"use client";

import React, { useState, useEffect, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Plus, Check, ShieldCheck, Zap, Loader2 } from "lucide-react";
import { StoreMark } from "./atoms";
import { useCurrency } from "@/context/CurrencyContext";
import { fetchDeals, DealItem, getOptimizedImageUrl } from "@/lib/api";

interface StreamItem {
  id: string;
  productId: number;
  name: string;
  store: string;
  storeDomain: string;
  from: number;
  to: number;
  currency: string;   // the currency `from` and `to` are already in (the API converted them)
  discount: number;
  image: string;
  at: number | null;   // when the price was really read; null when unknown
}

/** A deal's prices as the stream shows them: converted to the display currency, or - when its currency has no exchange rate - the store's own price in its own currency. */
const dealAmounts = (d: DealItem, fallbackCurrency: string) => {
  if (d.converted_price != null) {
    return { from: d.converted_original_price != null ? d.converted_original_price : d.converted_price, to: d.converted_price, currency: d.display_currency || fallbackCurrency };
  }
  return { from: d.native_original_price ?? d.native_price, to: d.native_price, currency: d.native_currency || fallbackCurrency };
};

const formatAgo = (at: number, now: number) => {
  const s = Math.max(1, Math.floor((now - at) / 1000));
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  return `${Math.floor(m / 60)}h ago`;
};

export const ArbitrageStream: React.FC<{
  onOpenTrackModal?: () => void;
  className?: string;
}> = ({ onOpenTrackModal, className = "" }) => {
  const { currency, formatPrice } = useCurrency();
  const [items, setItems] = useState<StreamItem[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [trackedIds, setTrackedIds] = useState<Set<string>>(new Set());
  const [isLoading, setIsLoading] = useState(true);

  const dealsPoolRef = useRef<DealItem[]>([]);
  const poolIndexRef = useRef(0);

  // Periodically refresh relative time stamps
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  // Fetch real deals from backend API
  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);

    fetchDeals(currency)
      .then((res) => {
        if (!isMounted) return;
        const liveDeals = res.deals || [];
        dealsPoolRef.current = liveDeals;

        if (liveDeals.length > 0) {
          // Initialize stream with top 4-5 real deals
          const initialItems: StreamItem[] = liveDeals.slice(0, 5).map((d, idx) => {
            const disc = d.discount_percent || 0;   // unknown stays unknown: never assume a discount
            const amounts = dealAmounts(d, currency);
            const slug = d.store_domain?.split(".")[0] || d.store_name?.toLowerCase().replace(/\s+/g, "") || "amazon";

            return {
              id: `stream-${d.product_id}-${slug}-${idx}`,
              productId: d.product_id,
              name: d.product_title,
              store: d.store_name,
              storeDomain: slug,
              from: amounts.from,
              to: amounts.to,
              currency: amounts.currency,
              discount: Math.round(disc),
              image: d.image_url || "",
              at: d.last_scraped_at ? Date.parse(d.last_scraped_at) : null,
            };
          });

          setItems(initialItems);
          poolIndexRef.current = 5 % liveDeals.length;
        }
      })
      .catch((err) => {
        console.error("Failed to fetch live deals for arbitrage stream:", err);
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [currency]);

  // Dynamic live drop ticker pulling authentic items from real deals pool
  useEffect(() => {
    const interval = setInterval(() => {
      const pool = dealsPoolRef.current;
      if (!pool || pool.length === 0) return;

      const nextDeal = pool[poolIndexRef.current % pool.length];
      poolIndexRef.current = (poolIndexRef.current + 1) % pool.length;

      const disc = nextDeal.discount_percent || 0;
      const amounts = dealAmounts(nextDeal, currency);
      const slug = nextDeal.store_domain?.split(".")[0] || nextDeal.store_name?.toLowerCase().replace(/\s+/g, "") || "amazon";

      const newItem: StreamItem = {
        id: `stream-${nextDeal.product_id}-${slug}`,
        productId: nextDeal.product_id,
        name: nextDeal.product_title,
        store: nextDeal.store_name,
        storeDomain: slug,
        from: amounts.from,
        to: amounts.to,
        currency: amounts.currency,
        discount: Math.round(disc),
        image: nextDeal.image_url || "",
        at: nextDeal.last_scraped_at ? Date.parse(nextDeal.last_scraped_at) : null,
      };

      // Re-adding a deal that is already on screen is not news (the feed used to repeat the same few products with fresh timestamps)
      setItems((prev) => (prev.some((p) => p.productId === newItem.productId && p.storeDomain === newItem.storeDomain)
        ? prev
        : [newItem, ...prev.slice(0, 4)]));
    }, 9000);

    return () => clearInterval(interval);
  }, []);

  const toggleTrack = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setTrackedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleItemClick = (productId: number) => {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId } }));
    }
  };

  return (
    <div
      className={`flex flex-col justify-between rounded-[28px] border border-white/10 bg-[#111217]/95 p-5 backdrop-blur-2xl shadow-xl ${className}`}
      data-testid="arbitrage-stream-card"
    >
      {/* Stream Header */}
      <div>
        <div className="flex items-center justify-between pb-3.5 border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5">
            <span className="relative flex h-2.5 w-2.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
            </span>
            <span className="font-display text-sm font-bold uppercase tracking-[0.14em] text-white">
              Live Arbitrage Feed
            </span>
          </div>

          <div className="flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2.5 py-1 text-[11px] font-semibold text-slate-300 border border-white/[0.08]">
            <Zap className="h-3 w-3 text-amber-400" />
            <span>850 Stores</span>
          </div>
        </div>

        {/* Live List Items */}
        {isLoading && items.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center gap-2 text-zinc-400 text-xs">
            <Loader2 className="w-5 h-5 animate-spin text-emerald-400" />
            <span>Connecting to live store feeds...</span>
          </div>
        ) : items.length > 0 ? (
          <ul className="mt-4 space-y-2.5">
            <AnimatePresence initial={false}>
              {items.map((item) => {
                const isFresh = item.at !== null && now - item.at < 6000;
                const isTracked = trackedIds.has(item.id);

                return (
                  <motion.li
                    key={item.id}
                    layout
                    initial={{ opacity: 0, y: -16, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, x: 20 }}
                    transition={{ type: "spring", stiffness: 350, damping: 28 }}
                    onClick={() => handleItemClick(item.productId)}
                    className={`group relative flex items-center gap-3 rounded-2xl border p-2.5 pr-3 transition-colors duration-300 cursor-pointer ${
                      isFresh
                        ? "border-emerald-500/40 bg-emerald-500/[0.08]"
                        : "border-white/[0.06] bg-white/[0.02] hover:border-white/15 hover:bg-white/[0.05]"
                    }`}
                  >
                    {/* Clean Transparent Container for product thumb */}
                    <div className="h-12 w-12 min-w-[48px] shrink-0 overflow-hidden rounded-xl bg-white/[0.04] border border-white/5 p-1.5 flex items-center justify-center">
                      {item.image ? (
                        <img
                          src={getOptimizedImageUrl(item.image, true)}
                          alt={item.name}
                          className="h-full w-full object-contain filter drop-shadow"
                          onError={(e) => {
                            (e.target as HTMLElement).style.display = "none";
                          }}
                        />
                      ) : (
                        <div className="text-[10px] text-zinc-500 font-mono">IMG</div>
                      )}
                    </div>

                    {/* Metadata */}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                        <StoreMark id={item.storeDomain} size={15} />
                        <span className="capitalize font-medium truncate max-w-[90px]">{item.store}</span>
                        <span className="text-slate-600">·</span>
                        <span className="text-slate-400 font-mono text-[10px]">
                          {item.at !== null ? `checked ${formatAgo(item.at, now)}` : "checked: unknown"}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-xs font-semibold text-white group-hover:text-amber-200 transition-colors">
                        {item.name}
                      </p>
                      <div className="mt-1 flex items-baseline gap-2">
                        <span className="text-xs font-extrabold text-emerald-300 tabular-nums">
                          {formatPrice(item.to, item.currency)}
                        </span>
                        {item.from > item.to && (
                          <span className="text-[10px] text-slate-500 line-through tabular-nums">
                            {formatPrice(item.from, item.currency)}
                          </span>
                        )}
                        {item.discount > 0 && (
                          <span className="rounded bg-emerald-500/15 px-1 text-[10px] font-bold text-emerald-400">
                            -{item.discount}%
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Track CTA */}
                    <button
                      type="button"
                      onClick={(e) => toggleTrack(item.id, e)}
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border transition-all ${
                        isTracked
                          ? "border-emerald-400 bg-emerald-400 text-black"
                          : "border-white/10 bg-white/5 text-slate-300 hover:border-white/30 hover:bg-white/10 hover:text-white"
                      }`}
                      title={isTracked ? "Tracking" : "Track price"}
                    >
                      {isTracked ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                    </button>
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        ) : (
          <div className="py-8 text-center text-zinc-500 text-xs">
            Monitoring 850 stores for drops...
          </div>
        )}
      </div>

      {/* Footer Verified Seal */}
      <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5 text-emerald-400 font-medium">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>Extractive Verified</span>
        </span>
        <span className="text-slate-400 font-mono text-[10px]">Autonomous Stream</span>
      </div>
    </div>
  );
};
