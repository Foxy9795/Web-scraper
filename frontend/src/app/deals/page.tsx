"use client";

import React, { useState, useEffect } from "react";
import { Navbar } from "../../components/Navbar";
import { api, DealItem } from "../../lib/api";
import { ProductImage } from "../../components/ProductImage";
import { StoreLogo } from "../../components/StoreLogo";
import {
  Flame,
  TrendingDown,
  Sparkles,
  ExternalLink,
  Tag,
  Store,
  Clock,
  Loader2,
  Percent,
  CheckCircle2
} from "lucide-react";
import Link from "next/link";

export default function DealsPage() {
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState("All");
  const [currency, setCurrency] = useState("USD");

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

  const categories = ["All", "Electronics", "Audio", "Gaming", "Wearables", "Footwear", "Apparel"];

  return (
    <div className="min-h-screen bg-black text-zinc-100 flex flex-col font-sans">
      <Navbar />

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 flex-1 w-full space-y-8">
        {/* Header Section */}
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-zinc-800/80 pb-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20 mb-2">
              <Flame className="w-3.5 h-3.5" />
              <span>Real-Time Arbitrage & Steals</span>
            </div>
            <h1 className="text-3xl font-extrabold text-white tracking-tight flex items-center gap-3">
              <Flame className="w-8 h-8 text-amber-400" />
              Deals & Price Drops Feed
            </h1>
            <p className="text-zinc-400 text-sm mt-1 max-w-2xl">
              Authentic, statistical price drop detection calculated from historical low price points across tracked retailers.
            </p>
          </div>

          {/* Currency Switcher */}
          <div className="flex items-center gap-2 bg-zinc-950 border border-zinc-800 rounded-xl p-1">
            {["USD", "INR", "GBP", "EUR"].map((c) => (
              <button
                key={c}
                onClick={() => setCurrency(c)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                  currency === c
                    ? "bg-amber-500 text-black font-black shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        {/* Category Filters */}
        <div className="flex items-center gap-2 overflow-x-auto pb-2 scrollbar-none">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              aria-label={`Filter deals by category ${cat}`}
              onClick={() => setCategory(cat)}
              className={`px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition border ${
                category === cat
                  ? "bg-amber-500/20 border-amber-500/40 text-amber-300"
                  : "bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        {/* Deals Content */}
        {loading ? (
          <div className="flex items-center justify-center py-24">
            <Loader2 className="w-8 h-8 text-amber-400 animate-spin" />
          </div>
        ) : deals.length === 0 ? (
          <div className="p-16 text-center rounded-2xl bg-zinc-950/50 border border-zinc-800">
            <TrendingDown className="w-12 h-12 text-zinc-600 mx-auto mb-3" />
            <h3 className="text-base font-bold text-zinc-300">No active deals found in this category</h3>
            <p className="text-xs text-zinc-500 mt-1">
              Check back soon as automated scheduled scrapers continuously detect price drops.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
            {deals.map((deal, idx) => {
              const isSteal = deal.deal_rating === "STEAL" || deal.discount_percent >= 30;
              return (
                <div
                  key={idx}
                  className="bg-zinc-950/90 border border-zinc-800 hover:border-amber-500/40 rounded-3xl p-5 flex flex-col justify-between transition-all duration-300 hover:shadow-2xl hover:shadow-amber-500/5 hover:-translate-y-1 group relative overflow-hidden"
                >
                  {/* Top Badge */}
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <span
                      className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-md flex items-center gap-1 ${
                        isSteal
                          ? "bg-rose-500/20 text-rose-400 border border-rose-500/30 animate-pulse"
                          : "bg-amber-500/20 text-amber-400 border border-amber-500/30"
                      }`}
                    >
                      <Flame className="w-3 h-3" />
                      {deal.deal_rating || (isSteal ? "STEAL" : "GREAT DEAL")}
                    </span>

                    {deal.is_all_time_low && (
                      <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                        All-Time Low
                      </span>
                    )}
                  </div>

                  {/* Image / Title */}
                  <div className="space-y-3">
                    <div className="w-full h-44 bg-black/80 rounded-2xl flex items-center justify-center p-3 border border-zinc-800/80 overflow-hidden relative group-hover:border-amber-500/20 transition">
                      <ProductImage
                        src={deal.image_url}
                        alt={deal.product_title}
                        title={deal.product_title}
                        category={deal.category}
                        className="max-h-full max-w-full object-contain filter drop-shadow-md group-hover:scale-105 transition duration-300"
                      />
                    </div>

                    <div>
                      <h3 className="font-bold text-white text-sm group-hover:text-amber-300 transition line-clamp-2 leading-snug">
                        {deal.product_title}
                      </h3>
                      <div className="flex items-center gap-2 mt-2 text-xs text-zinc-400">
                        <StoreLogo domain={deal.store_domain} size={20} className="rounded-md" />
                        <span className="font-medium text-zinc-300">{deal.store_name}</span>
                      </div>
                    </div>
                  </div>

                  {/* Price & Action */}
                  <div className="mt-4 pt-4 border-t border-zinc-800/80 flex items-end justify-between">
                    <div>
                      <div className="text-2xl font-black text-white font-mono tracking-tight">
                        {currency} {deal.converted_price.toFixed(2)}
                      </div>
                      {deal.discount_percent > 0 && (
                        <div className="text-xs font-bold text-emerald-400 flex items-center gap-1 mt-0.5 font-mono">
                          <TrendingDown className="w-3.5 h-3.5" />
                          <span>{deal.discount_percent}% OFF</span>
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <Link
                        href={`/products/${deal.product_id}`}
                        className="px-3.5 py-2 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-zinc-200 text-xs font-bold transition"
                      >
                        View
                      </Link>
                      <a
                        href={deal.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-2 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400 hover:bg-amber-500 hover:text-black font-black transition"
                        title="Open Retailer URL"
                      >
                        <ExternalLink className="w-4 h-4" />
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
