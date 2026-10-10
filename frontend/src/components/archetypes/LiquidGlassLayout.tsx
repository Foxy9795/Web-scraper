"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Sparkles, Eye, RefreshCw, Layers, Compass, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function LiquidGlassLayout({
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
      {/* Floating Dynamic Fluid Lighting Spheres */}
      <div className="absolute -top-10 left-10 w-96 h-96 bg-cyan-500/25 rounded-full blur-[140px] pointer-events-none" />
      <div className="absolute top-1/3 right-10 w-80 h-80 bg-blue-600/20 rounded-full blur-[130px] pointer-events-none" />
      <div className="absolute bottom-10 left-1/4 w-96 h-96 bg-emerald-500/20 rounded-full blur-[140px] pointer-events-none" />

      {/* Spatial Glass Hero Banner */}
      <section className="relative z-10 w-full rounded-3xl p-8 sm:p-10 mb-8 overflow-hidden bg-white/[0.07] border border-white/20 backdrop-blur-3xl shadow-[0_8px_32px_0_rgba(0,0,0,0.37)] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/10 border border-white/20 text-white text-xs font-semibold backdrop-blur-xl">
            <Layers className="w-3.5 h-3.5 text-cyan-300" />
            <span>Spatial Acrylic Architecture • VisionOS Glass</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white drop-shadow-md">
            Liquid Glassmorphism
          </h1>
          <p className="text-sm text-zinc-300 max-w-xl">
            Translucent spatial cards floating over dynamic ambient light. 850 live store feeds refracted in real time.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="px-6 py-4 rounded-3xl bg-white/[0.08] backdrop-blur-2xl border border-white/20 text-center shadow-lg">
            <div className="text-3xl font-black text-white">{products.length}</div>
            <div className="text-[10px] text-zinc-300 uppercase tracking-widest font-semibold">Refracted Feeds</div>
          </div>
        </div>
      </section>

      {/* Translucent Glass Search & Category Row */}
      <div className="relative z-10 flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="flex-1 max-w-xl">
          <div className="relative flex items-center">
            <Search className="absolute left-4 w-4 h-4 text-zinc-300" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search spatial catalog..."
              className="w-full pl-11 pr-24 py-3 bg-white/[0.06] border border-white/20 rounded-2xl text-sm text-white placeholder-zinc-400 backdrop-blur-2xl focus:outline-none focus:border-white/40 shadow-inner"
            />
            <button
              type="submit"
              className="absolute right-2 px-4 py-1.5 bg-white text-black font-bold rounded-xl text-xs shadow-md hover:bg-zinc-200 transition-colors"
            >
              Search
            </button>
          </div>
        </form>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onRefresh}
            className="p-3 bg-white/[0.06] border border-white/20 rounded-2xl text-zinc-200 hover:text-white backdrop-blur-2xl transition-colors shadow-md"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? "animate-spin text-cyan-300" : ""}`} />
          </button>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="bg-[#0b0c10]/70 border border-white/20 px-4 py-2.5 rounded-2xl text-xs font-semibold text-white backdrop-blur-2xl focus:outline-none cursor-pointer"
          >
            <option value="default">Spatial: Featured</option>
            <option value="discount">Spatial: Highest Spread</option>
            <option value="price_asc">Spatial: Low to High</option>
            <option value="price_desc">Spatial: High to Low</option>
          </select>
        </div>
      </div>

      {/* Floating Category Glass Pills */}
      <div className="relative z-10 flex items-center gap-2 overflow-x-auto pb-4 mb-8 no-scrollbar">
        {categories.map((cat) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-all whitespace-nowrap backdrop-blur-2xl ${
                isSelected
                  ? "bg-white text-black shadow-lg font-bold"
                  : "bg-white/[0.06] border border-white/15 text-zinc-300 hover:bg-white/[0.12] hover:text-white"
              }`}
            >
              {cat}
            </button>
          );
        })}
      </div>

      {/* Floating Spatial Cards */}
      <div className="relative z-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {products.map((prod) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;

          return (
            <div
              key={prod.id}
              className="rounded-3xl p-5 bg-white/[0.07] border border-white/20 hover:border-white/40 backdrop-blur-3xl shadow-[0_8px_32px_0_rgba(0,0,0,0.3)] hover:shadow-[0_16px_48px_0_rgba(0,0,0,0.45)] transition-all flex flex-col justify-between group"
            >
              <div>
                <div className="relative aspect-square w-full rounded-2xl bg-black/30 border border-white/10 mb-4 p-4 flex items-center justify-center overflow-hidden">
                  {imgUrl ? (
                    <Image
                      src={imgUrl}
                      alt={prod.title}
                      fill
                      sizes="250px"
                      className="object-contain p-2 group-hover:scale-105 transition-transform duration-300"
                      unoptimized
                    />
                  ) : (
                    <span className="text-zinc-500 text-xs uppercase">{prod.category}</span>
                  )}

                  {prod.discount_percent > 0 && (
                    <div className="absolute top-2 right-2 bg-white/20 border border-white/30 text-white backdrop-blur-md text-[10px] font-black px-2.5 py-0.5 rounded-full">
                      -{Math.round(prod.discount_percent)}%
                    </div>
                  )}
                </div>

                <span className="text-[10px] font-semibold text-zinc-400 uppercase tracking-widest block mb-1">
                  {prod.brand || prod.category}
                </span>
                <Link
                  href={`/products/${prod.canonical_slug || prod.id}`}
                  className="font-bold text-sm text-white line-clamp-2 hover:text-cyan-300 transition-colors mb-3 block"
                >
                  {prod.title}
                </Link>
              </div>

              <div className="pt-3 border-t border-white/10 flex items-baseline justify-between mt-auto">
                <div>
                  <div className="text-xl font-black text-white">
                    {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </div>
                  {originalPrice && (
                    <div className="line-through text-xs text-zinc-400">
                      {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => onQuickView(prod.id)}
                  className="p-2 rounded-xl bg-white/10 hover:bg-white text-zinc-200 hover:text-black border border-white/20 transition-all shadow-md"
                >
                  <Eye className="w-4 h-4" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
