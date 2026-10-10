"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Sparkles, Eye, RefreshCw, Zap, Compass, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function CosmicAuroraLayout({
  products,
  isLoading,
  currencySymbol,
  selectedCategory,
  setSelectedCategory,
  categories,
  searchQuery,
  setSearchQuery,
  onSearchSubmit,
  sortBy,
  setSortBy,
  onQuickView,
  onRefresh,
}: ArchetypeLayoutProps) {
  return (
    <div className="w-full text-white relative">
      {/* Background Luminescent Nebula Orbs */}
      <div className="absolute top-10 left-1/4 -translate-x-1/2 w-96 h-96 bg-purple-600/20 rounded-full blur-[120px] pointer-events-none" />
      <div className="absolute top-40 right-10 w-96 h-96 bg-rose-600/20 rounded-full blur-[120px] pointer-events-none" />
      <div className="absolute bottom-20 left-1/3 w-80 h-80 bg-cyan-600/15 rounded-full blur-[100px] pointer-events-none" />

      {/* Aurora Gradient Pill Hero */}
      <section className="relative z-10 w-full rounded-3xl p-8 sm:p-10 mb-8 overflow-hidden bg-gradient-to-r from-violet-950/70 via-fuchsia-950/50 to-indigo-950/70 border border-purple-500/30 backdrop-blur-2xl shadow-[0_0_50px_rgba(168,85,247,0.15)] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-purple-500/20 border border-purple-400/40 text-purple-200 text-xs font-semibold backdrop-blur-md">
            <Sparkles className="w-3.5 h-3.5 text-purple-300 animate-spin" />
            <span>Cosmic Arbitrage Engine • Multi-Galaxy Sync</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-black tracking-tight bg-gradient-to-r from-white via-purple-100 to-rose-200 bg-clip-text text-transparent">
            Luminescent Price Discovery
          </h1>
          <p className="text-sm text-purple-200/70 max-w-xl">
            Real-time orbital tracking across 850 retail clusters with interstellar discount detection.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="px-5 py-3 rounded-2xl bg-white/10 backdrop-blur-xl border border-white/20 text-center">
            <div className="text-2xl font-black text-white">{products.length}</div>
            <div className="text-[10px] text-purple-200 uppercase tracking-widest">Active Horizons</div>
          </div>
        </div>
      </section>

      {/* Holographic Search & Filters */}
      <div className="relative z-10 flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="flex-1 max-w-xl">
          <div className="relative flex items-center">
            <Search className="absolute left-4 w-4 h-4 text-purple-300" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search constellations, gadgets, fashion..."
              className="w-full pl-11 pr-24 py-3 bg-purple-950/30 border border-purple-500/30 rounded-2xl text-sm text-white placeholder-purple-300/40 backdrop-blur-xl focus:outline-none focus:border-purple-400 focus:ring-2 focus:ring-purple-500/30"
            />
            <button
              type="submit"
              className="absolute right-2 px-4 py-1.5 bg-gradient-to-r from-violet-500 to-fuchsia-500 text-white rounded-xl text-xs font-bold shadow-lg shadow-purple-500/30"
            >
              Scan
            </button>
          </div>
        </form>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onRefresh}
            className="p-3 bg-purple-950/40 border border-purple-500/30 rounded-2xl text-purple-300 hover:text-white backdrop-blur-xl"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? "animate-spin" : ""}`} />
          </button>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="bg-purple-950/40 border border-purple-500/30 px-4 py-2.5 rounded-2xl text-xs font-semibold text-purple-200 backdrop-blur-xl focus:outline-none cursor-pointer"
          >
            <option value="default" className="bg-[#120d24]">Cosmic Featured</option>
            <option value="discount" className="bg-[#120d24]">Supernova Discounts</option>
            <option value="price_asc" className="bg-[#120d24]">Price: Low to High</option>
            <option value="price_desc" className="bg-[#120d24]">Price: High to Low</option>
            <option value="stores" className="bg-[#120d24]">Multi-Orbit Stores</option>
          </select>
        </div>
      </div>

      {/* Iridescent Category Pills */}
      <div className="relative z-10 flex items-center gap-2 overflow-x-auto pb-4 mb-8 no-scrollbar">
        {categories.map((cat) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-4 py-1.5 rounded-full text-xs font-medium transition-all whitespace-nowrap ${
                isSelected
                  ? "bg-gradient-to-r from-violet-500 via-fuchsia-500 to-pink-500 text-white shadow-lg shadow-purple-500/25 font-bold"
                  : "bg-white/5 border border-purple-500/20 text-purple-200 hover:border-purple-400 hover:text-white"
              }`}
            >
              {cat}
            </button>
          );
        })}
      </div>

      {/* Floating Holographic Cards */}
      <div className="relative z-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {isLoading ? (
          [...Array(8)].map((_, i) => (
            <div key={i} className="h-80 rounded-3xl bg-purple-950/20 border border-purple-500/20 animate-pulse" />
          ))
        ) : products.length > 0 ? (
          products.map((prod) => {
            const imgUrl = getOptimizedImageUrl(prod.image_url);
            const originalPrice = prod.original_price_converted || prod.original_price;
            const discount = prod.discount_percent || 0;

            return (
              <div
                key={prod.id}
                className="group relative rounded-3xl p-5 bg-gradient-to-b from-purple-950/30 to-indigo-950/20 border border-purple-500/20 hover:border-purple-400/50 backdrop-blur-xl shadow-[0_0_30px_rgba(147,51,234,0.08)] hover:shadow-[0_0_40px_rgba(217,70,239,0.2)] transition-all flex flex-col justify-between"
              >
                <div>
                  <div className="relative aspect-square w-full rounded-2xl bg-black/40 border border-purple-500/20 mb-4 p-4 flex items-center justify-center overflow-hidden">
                    {imgUrl ? (
                      <Image
                        src={imgUrl}
                        alt={prod.title}
                        fill
                        sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw"
                        className="object-contain p-2 group-hover:scale-105 transition-transform"
                        unoptimized
                      />
                    ) : (
                      <span className="text-xs text-purple-400/60 uppercase">{prod.category}</span>
                    )}

                    {discount > 0 && (
                      <div className="absolute top-2 right-2 bg-gradient-to-r from-fuchsia-600 to-rose-600 text-white text-[10px] font-black px-2.5 py-0.5 rounded-full shadow-md">
                        -{Math.round(discount)}%
                      </div>
                    )}
                  </div>

                  <span className="text-[11px] font-semibold text-purple-300 uppercase tracking-wide">
                    {prod.brand || prod.category}
                  </span>
                  <Link
                    href={`/products/${prod.canonical_slug || prod.id}`}
                    className="block font-bold text-sm text-white line-clamp-2 hover:text-purple-300 transition-colors mt-0.5 mb-2"
                  >
                    {prod.title}
                  </Link>
                </div>

                <div className="pt-3 border-t border-purple-500/20 flex items-baseline justify-between mt-auto">
                  <div>
                    <div className="text-xl font-black bg-gradient-to-r from-white via-purple-100 to-fuchsia-200 bg-clip-text text-transparent">
                      {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </div>
                    {originalPrice && (
                      <div className="line-through text-xs text-purple-300/40">
                        {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => onQuickView(prod.id)}
                    className="p-2 rounded-xl bg-purple-500/20 hover:bg-purple-500/40 text-purple-200 border border-purple-400/30 transition-colors"
                  >
                    <Eye className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })
        ) : (
          <div className="col-span-full p-12 text-center text-purple-300/60">
            No cosmic anomalies discovered.
          </div>
        )}
      </div>
    </div>
  );
}
