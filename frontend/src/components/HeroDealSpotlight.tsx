"use client";

import React, { useState } from "react";
import Link from "next/link";
import { TrendingDown, Store, Flame, Bell, ArrowRight, CheckCircle2, ShieldCheck, Sparkles, ExternalLink } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";

interface FeaturedDeal {
  id: number;
  title: string;
  category: string;
  imageUrl: string;
  bestPrice: number;
  originalPrice: number;
  savings: number;
  savingsPercent: number;
  bestStore: string;
  inStock: boolean;
  stores: {
    name: string;
    price: number;
    inStock: boolean;
    isBest: boolean;
    url: string;
  }[];
}

const FEATURED_DEALS: FeaturedDeal[] = [
  {
    id: 2,
    title: "AMD Ryzen 7 7800X3D 8-Core 16-Thread Desktop Processor",
    category: "Computers & Processors",
    imageUrl: "https://c1.neweggimages.com/ProductImage/19-113-793-01.jpg",
    bestPrice: 389.0,
    originalPrice: 449.99,
    savings: 60.99,
    savingsPercent: 14,
    bestStore: "Walmart & Newegg",
    inStock: true,
    stores: [
      { name: "Walmart", price: 389.0, inStock: true, isBest: true, url: "https://www.walmart.com" },
      { name: "Newegg", price: 389.0, inStock: true, isBest: true, url: "https://www.newegg.com" },
      { name: "Best Buy", price: 399.99, inStock: true, isBest: false, url: "https://www.bestbuy.com" },
      { name: "Amazon", price: 449.99, inStock: true, isBest: false, url: "https://www.amazon.com" },
    ],
  },
  {
    id: 1,
    title: "Sony WH-1000XM5 Wireless Noise-Canceling Headphones",
    category: "Audio & Headphones",
    imageUrl: "https://m.media-amazon.com/images/I/61+ElP4fQSL._AC_SL1500_.jpg",
    bestPrice: 348.0,
    originalPrice: 399.99,
    savings: 51.99,
    savingsPercent: 13,
    bestStore: "Best Buy",
    inStock: true,
    stores: [
      { name: "Best Buy", price: 348.0, inStock: true, isBest: true, url: "https://www.bestbuy.com" },
      { name: "Amazon", price: 399.99, inStock: true, isBest: false, url: "https://www.amazon.com" },
      { name: "Walmart", price: 399.0, inStock: true, isBest: false, url: "https://www.walmart.com" },
      { name: "Target", price: 399.99, inStock: true, isBest: false, url: "https://www.target.com" },
    ],
  },
  {
    id: 3,
    title: "Nike Air Max 270 Men's Running Shoes",
    category: "Footwear & Apparel",
    imageUrl: "https://static.nike.com/a/images/t_PDP_1728_v1/f_auto,q_auto:eco/awjogtdnqxniqqk0wpgf/air-max-270-mens-shoes-KkLcGR.png",
    bestPrice: 129.99,
    originalPrice: 160.0,
    savings: 30.01,
    savingsPercent: 19,
    bestStore: "Nike Official",
    inStock: true,
    stores: [
      { name: "Nike Store", price: 129.99, inStock: true, isBest: true, url: "https://www.nike.com" },
      { name: "Foot Locker", price: 149.99, inStock: true, isBest: false, url: "https://www.footlocker.com" },
      { name: "JD Sports", price: 155.0, inStock: true, isBest: false, url: "https://www.jdsports.com" },
      { name: "Amazon", price: 160.0, inStock: true, isBest: false, url: "https://www.amazon.com" },
    ],
  },
];

export const HeroDealSpotlight: React.FC = () => {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const { currencySymbol, convertPrice, currency } = useCurrency();
  const deal = FEATURED_DEALS[selectedIdx];

  // The source amounts are USD and the display currency is one of the supported ones, so a rate always exists.
  const displayBest = convertPrice(deal.bestPrice, "USD", currency) ?? 0;
  const displayOrig = convertPrice(deal.originalPrice, "USD", currency) ?? 0;
  const displaySavings = displayOrig - displayBest;

  return (
    <div className="w-full my-8">
      {/* Deal Spotlight Container */}
      <div className="relative rounded-3xl bg-gradient-to-b from-[#18181c] to-[#101014] border border-white/[0.1] shadow-2xl overflow-hidden p-6 sm:p-8 lg:p-10">
        
        {/* Subtle Ambient Radial Lighting */}
        <div className="absolute top-0 right-1/4 w-96 h-96 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute bottom-0 left-1/4 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl pointer-events-none" />

        {/* Section Header with Product Selector Pills */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8 pb-6 border-b border-white/[0.08] relative z-10">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 mb-2">
              <Flame className="w-3.5 h-3.5 fill-emerald-400 text-emerald-400" />
              <span>LIVE DEAL SHOWDOWN</span>
            </div>
            <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
              Real-Time Store Price Comparison
            </h2>
          </div>

          {/* Deal Switcher Tabs */}
          <div className="flex items-center gap-1.5 p-1 rounded-xl bg-black/40 border border-white/[0.08]">
            {FEATURED_DEALS.map((d, idx) => (
              <button
                key={d.id}
                type="button"
                onClick={() => setSelectedIdx(idx)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                  selectedIdx === idx
                    ? "bg-white text-black shadow-md font-bold"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                {d.title.split(" ")[0]} {d.title.split(" ")[1]}
              </button>
            ))}
          </div>
        </div>

        {/* Spotlight Showcase Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center relative z-10">
          
          {/* Left: Product Media & Value Summary */}
          <div className="lg:col-span-5 flex flex-col items-center text-center sm:text-left sm:items-start">
            <div className="relative w-64 h-64 sm:w-72 sm:h-72 rounded-2xl bg-black/50 border border-white/[0.08] p-6 flex items-center justify-center mb-6 shadow-inner group overflow-hidden">
              <div className="absolute inset-0 bg-gradient-to-tr from-emerald-500/5 to-transparent pointer-events-none" />
              
              <img
                src={deal.imageUrl}
                alt={deal.title}
                className="max-h-full max-w-full object-contain filter drop-shadow-2xl group-hover:scale-105 transition-transform duration-500"
              />

              <div className="absolute top-3 left-3 flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-500 text-black shadow-lg">
                <TrendingDown className="w-3.5 h-3.5 stroke-[2.5]" />
                <span>SAVE {currencySymbol}{displaySavings.toFixed(0)}</span>
              </div>
            </div>

            <span className="text-xs font-semibold uppercase tracking-wider text-emerald-400 mb-1">
              {deal.category}
            </span>
            <h3 className="text-lg sm:text-xl font-bold text-white mb-3 line-clamp-2 leading-snug">
              {deal.title}
            </h3>

            <div className="flex items-baseline gap-3 mb-4">
              <span className="text-3xl sm:text-4xl font-black text-white tracking-tight">
                {currencySymbol}{displayBest.toFixed(2)}
              </span>
              <span className="text-base text-zinc-500 line-through">
                {currencySymbol}{displayOrig.toFixed(2)}
              </span>
              <span className="text-xs font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/25 px-2 py-0.5 rounded-full">
                {deal.savingsPercent}% OFF
              </span>
            </div>

            <Link
              href={`/products/${deal.id}`}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all shadow-[0_0_20px_rgba(16,185,129,0.3)] hover:shadow-[0_0_25px_rgba(16,185,129,0.45)] cursor-pointer"
            >
              <span>View 90-Day Price History</span>
              <ArrowRight className="w-4 h-4 stroke-[2.5]" />
            </Link>
          </div>

          {/* Right: Live Retailer Comparison Showdown Table */}
          <div className="lg:col-span-7">
            <div className="rounded-2xl bg-black/60 border border-white/[0.08] p-5 sm:p-6 shadow-xl">
              <div className="flex items-center justify-between mb-4 pb-3 border-b border-white/[0.06]">
                <div className="flex items-center gap-2">
                  <Store className="w-4 h-4 text-emerald-400" />
                  <span className="text-sm font-bold text-white">Live Store Prices</span>
                </div>
                <span className="text-xs text-zinc-400">
                  Prices from the latest scrape of each store
                </span>
              </div>

              {/* Stores List */}
              <div className="space-y-3">
                {deal.stores.map((store) => {
                  const storePriceConverted = convertPrice(store.price, "USD", currency) ?? 0;
                  const isLowest = store.isBest;
                  const diffFromBest = storePriceConverted - displayBest;

                  return (
                    <div
                      key={store.name}
                      className={`p-3.5 sm:p-4 rounded-xl border transition-all flex items-center justify-between gap-4 ${
                        isLowest
                          ? "bg-emerald-500/10 border-emerald-500/40 shadow-[0_0_15px_rgba(16,185,129,0.1)]"
                          : "bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.04]"
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <div className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-xs ${
                          isLowest ? "bg-emerald-500 text-black" : "bg-white/[0.08] text-white"
                        }`}>
                          {store.name.slice(0, 2).toUpperCase()}
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-bold text-white">{store.name}</span>
                            {isLowest && (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500 text-black uppercase">
                                Lowest Price
                              </span>
                            )}
                          </div>
                          <span className="text-xs text-zinc-400 flex items-center gap-1 mt-0.5">
                            <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                            <span>In Stock • Ready to ship</span>
                          </span>
                        </div>
                      </div>

                      <div className="text-right">
                        <div className="text-base sm:text-lg font-black text-white">
                          {currencySymbol}{storePriceConverted.toFixed(2)}
                        </div>
                        {diffFromBest > 0 ? (
                          <span className="text-xs text-rose-400 font-medium">
                            +{currencySymbol}{diffFromBest.toFixed(2)} higher
                          </span>
                        ) : (
                          <span className="text-xs text-emerald-400 font-bold">
                            Best Deal Online
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Bottom Insight Card */}
              <div className="mt-5 p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] flex items-center justify-between text-xs text-zinc-300">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
                  <span>
                    Buying from <strong>{deal.bestStore}</strong> saves you <strong>{currencySymbol}{displaySavings.toFixed(2)}</strong> right now.
                  </span>
                </div>
                <Link
                  href={`/products/${deal.id}`}
                  className="text-emerald-400 font-bold hover:underline shrink-0 ml-2"
                >
                  Track Item
                </Link>
              </div>

            </div>
          </div>

        </div>

      </div>
    </div>
  );
};
