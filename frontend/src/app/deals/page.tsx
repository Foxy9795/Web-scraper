"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { api, DealItem } from "@/lib/api";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { ProductImage } from "@/components/ProductImage";
import { StoreLogo } from "@/components/StoreLogo";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";
import {
  Flame,
  TrendingDown,
  ExternalLink,
  Store,
  Loader2,
  ArrowUpRight,
  Sparkles,
  Zap
} from "lucide-react";
import { ArbitrageStream } from "@/components/pricehound/ArbitrageStream";

export default function DealsPage() {
  const { currency, convertOrNative } = useCurrency();
  const { playClickSound } = useSettings();
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState("All");

  useEffect(() => {
    const fetchDeals = async () => {
      setLoading(true);
      try {
        const data = await api.getDeals(currency, category === "All" ? "" : category);
        setDeals(data.deals || []);
      } catch (err) {
        console.error("Failed to load deals", err);
      } finally {
        setLoading(false);
      }
    };
    fetchDeals();
  }, [category, currency]);

  const categories = ["All", "Electronics", "Audio", "Gaming", "Computers", "Footwear", "Apparel"];

  return (
    <div className="w-full flex-1 flex flex-col">
      <main className="max-w-7xl 2xl:max-w-[1720px] mx-auto px-4 sm:px-6 lg:px-8 py-8 flex-1 w-full space-y-6">
        
        {/* Header Section */}
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-white/[0.08] pb-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-mono font-medium bg-amber-500/10 text-amber-400 border border-amber-500/25 mb-3">
              <Flame className="w-3.5 h-3.5 text-amber-400" />
              <span>Real-Time Arbitrage & Steals</span>
            </div>
            <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight flex items-center gap-3">
              Live Arbitrage Feed
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-1 max-w-2xl leading-relaxed">
              Authentic price drops and cross-retailer arbitrage gaps calculated from live verified pricing across 850 stores.
            </p>
          </div>
        </div>

        {/* Live Arbitrage Stream Component */}
        <ArbitrageStream />

        {/* Category Filters */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-2 scrollbar-none">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              aria-label={`Filter deals by category ${cat}`}
              onClick={() => {
                playClickSound();
                setCategory(cat);
              }}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all cursor-pointer ${
                category === cat
                  ? "bg-white text-black font-bold shadow-sm"
                  : "bg-white/[0.04] text-zinc-400 hover:text-white hover:bg-white/[0.08] border border-white/[0.06]"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        {/* Deals Grid */}
        {loading ? (
          <div className="flex items-center justify-center py-24">
            <Loader2 className="w-8 h-8 text-emerald-400 animate-spin" />
          </div>
        ) : deals.length === 0 ? (
          <div className="p-16 text-center rounded-2xl bg-[#121215] border border-white/[0.08]">
            <TrendingDown className="w-12 h-12 text-zinc-600 mx-auto mb-3" />
            <h3 className="text-base font-bold text-zinc-300">No active deals found in this category</h3>
            <p className="text-xs text-zinc-500 mt-1">
              PriceHound continuously monitors live price drops across all 850 stores.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {deals.map((deal, idx) => {
              const isSteal = deal.deal_rating === "STEAL" || deal.discount_percent >= 30;
              // In the display currency when there is an exchange rate, otherwise the store's own price in its own currency.
              const shownPrice = convertOrNative(deal.native_price, deal.native_currency, currency);

              return (
                <div
                  key={idx}
                  className="bg-[#121215] border border-white/[0.08] hover:border-emerald-500/40 rounded-2xl p-4 sm:p-5 flex flex-col justify-between transition-all duration-300 shadow-sm hover:shadow-xl group"
                >
                  <div>
                    {/* Top Badges */}
                    <div className="flex items-center justify-between gap-2 mb-3">
                      <span
                        className={`text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded-md flex items-center gap-1 ${
                          isSteal
                            ? "bg-rose-500/15 text-rose-300 border border-rose-500/30 animate-pulse"
                            : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                        }`}
                      >
                        <Flame className="w-3 h-3 text-rose-400" />
                        {deal.deal_rating || (isSteal ? "STEAL" : "GREAT DEAL")}
                      </span>

                      {deal.is_all_time_low && (
                        <span className="text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          ALL-TIME LOW
                        </span>
                      )}
                    </div>

                    {/* Image Canvas */}
                    <div className="w-full h-44 bg-black/40 rounded-xl flex items-center justify-center p-3 border border-white/[0.06] overflow-hidden relative mb-3">
                      <ProductImage
                        src={deal.image_url}
                        alt={deal.product_title}
                        title={deal.product_title}
                        category={deal.category}
                        className="max-h-full max-w-full object-contain filter drop-shadow-md group-hover:scale-105 transition-transform duration-500"
                      />
                    </div>

                    {/* Title & Store */}
                    <h3 className="font-semibold text-white text-sm group-hover:text-emerald-300 transition-colors line-clamp-2 leading-snug mb-2">
                      {deal.product_title}
                    </h3>

                    <div className="flex items-center gap-2 text-xs text-zinc-400">
                      <StoreLogo domain={deal.store_domain} size={18} className="rounded-md" />
                      <span className="font-medium text-zinc-300">{deal.store_name}</span>
                    </div>
                  </div>

                  {/* Price & Actions */}
                  <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-end justify-between">
                    <div>
                      <div className="text-xl sm:text-2xl font-bold text-white font-mono tracking-tight">
                        {getCurrencySymbol(shownPrice.currency)}{shownPrice.value.toFixed(2)}
                      </div>
                      {deal.discount_percent > 0 && (
                        <div className="text-xs font-mono font-bold text-emerald-400 flex items-center gap-1 mt-0.5">
                          <TrendingDown className="w-3 h-3" />
                          <span>{deal.discount_percent}% OFF</span>
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5">
                      <Link
                        href={`/products/${deal.product_id}`}
                        onClick={() => playClickSound()}
                        className="px-3 py-1.5 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-white text-xs font-semibold transition-colors"
                      >
                        Compare
                      </Link>
                      <a
                        href={cleanStoreUrl(deal.url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        referrerPolicy="no-referrer"
                        className="p-1.5 rounded-lg bg-emerald-500 text-black hover:bg-emerald-400 font-bold transition-colors"
                        title="Open Retailer Link"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
