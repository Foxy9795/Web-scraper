"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Zap, Flame, Eye, RefreshCw, ArrowUpRight, Search, Tag } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

const BRUTAL_BG_COLORS = [
  "bg-[#fef08a]", // Yellow
  "bg-[#bef264]", // Lime
  "bg-[#fed7aa]", // Peach
  "bg-[#a7f3d0]", // Mint
  "bg-[#fbcfe8]", // Pink
  "bg-[#bae6fd]", // Sky
];

export function AcidBrutalistLayout({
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
    <div className="w-full text-black selection:bg-black selection:text-[#fef08a]">
      {/* Brutalist Hero Poster */}
      <section className="bg-[#ccff00] border-4 border-black p-6 sm:p-8 rounded-none shadow-[8px_8px_0px_#000000] mb-8 relative overflow-hidden">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 relative z-10">
          <div>
            <div className="inline-block bg-black text-[#ccff00] font-black text-xs uppercase px-3 py-1 mb-2 tracking-widest border-2 border-black rotate-[-1deg]">
              RAW ARBITRAGE RADAR // ZERO FLUFF
            </div>
            <h1 className="text-4xl sm:text-6xl font-black uppercase tracking-tight text-black leading-none">
              PRICEHOUND <span className="underline decoration-4">UNLEASHED</span>
            </h1>
            <p className="font-bold text-sm sm:text-base mt-2 max-w-xl text-black">
              850+ stores scraped live. If it’s cheap, it gets hunted. Zero sponsored garbage.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className="bg-[#ff0055] text-white font-black text-sm px-6 py-4 border-4 border-black shadow-[4px_4px_0px_#000] rotate-[3deg] uppercase">
              ★ {products.length} DEALS ACTIVE ★
            </div>
          </div>
        </div>
      </section>

      {/* Brutalist Controls Row */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="flex-1 flex gap-2">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="TYPE BRAND OR PRODUCT..."
            className="flex-1 bg-white border-4 border-black px-4 py-3 font-black text-sm uppercase placeholder-zinc-400 shadow-[4px_4px_0px_#000] focus:outline-none focus:bg-[#fef08a]"
          />
          <button
            type="submit"
            className="bg-black hover:bg-zinc-800 text-white font-black px-6 py-3 border-4 border-black uppercase shadow-[4px_4px_0px_#000] active:translate-x-1 active:translate-y-1 active:shadow-none transition-all"
          >
            HUNT!
          </button>
        </form>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onRefresh}
            title="Refresh feed"
            className="bg-white border-4 border-black p-3 font-black shadow-[4px_4px_0px_#000] active:translate-x-1 active:translate-y-1 active:shadow-none transition-all"
          >
            <RefreshCw className={`w-5 h-5 ${isLoading ? "animate-spin" : ""}`} />
          </button>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="bg-white border-4 border-black px-4 py-3 font-black text-xs uppercase shadow-[4px_4px_0px_#000] focus:outline-none cursor-pointer"
          >
            <option value="default">FEATURED</option>
            <option value="discount">DISCOUNT %</option>
            <option value="price_asc">PRICE: LOW-HIGH</option>
            <option value="price_desc">PRICE: HIGH-LOW</option>
            <option value="stores">MOST STORES</option>
          </select>
        </div>
      </div>

      {/* Chunky Category Tags */}
      <div className="flex flex-wrap gap-2 mb-8">
        {categories.map((cat, idx) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`font-black text-xs uppercase px-4 py-2 border-3 border-black transition-all ${
                isSelected
                  ? "bg-black text-[#ccff00] shadow-[3px_3px_0px_#000] translate-x-[-2px] translate-y-[-2px]"
                  : "bg-white text-black shadow-[3px_3px_0px_#000] hover:bg-[#bef264]"
              }`}
            >
              {cat}
            </button>
          );
        })}
      </div>

      {/* Brutalist Sticker Card Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {isLoading ? (
          [...Array(8)].map((_, i) => (
            <div key={i} className="h-80 bg-zinc-200 border-4 border-black animate-pulse shadow-[6px_6px_0px_#000]" />
          ))
        ) : products.length > 0 ? (
          products.map((prod, idx) => {
            const cardBg = BRUTAL_BG_COLORS[idx % BRUTAL_BG_COLORS.length];
            const imgUrl = getOptimizedImageUrl(prod.image_url);
            const originalPrice = prod.original_price_converted || prod.original_price;
            const discount = prod.discount_percent || 0;

            return (
              <div
                key={prod.id}
                className={`${cardBg} border-4 border-black p-5 shadow-[6px_6px_0px_#000] hover:shadow-[10px_10px_0px_#000] hover:-translate-x-1 hover:-translate-y-1 transition-all flex flex-col justify-between relative group`}
              >
                {/* Tilted Discount Sticker */}
                {discount > 0 && (
                  <div className="absolute -top-3 -right-2 bg-[#ff0055] text-white font-black text-xs px-3 py-1 border-2 border-black rotate-6 shadow-[2px_2px_0px_#000] z-20">
                    -{Math.round(discount)}% OFF
                  </div>
                )}

                {/* Image Well */}
                <div className="bg-white border-3 border-black aspect-square w-full mb-4 p-4 flex items-center justify-center relative overflow-hidden">
                  {imgUrl ? (
                    <Image
                      src={imgUrl}
                      alt={prod.title}
                      fill
                      sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw"
                      className="object-contain p-2"
                      unoptimized
                    />
                  ) : (
                    <span className="font-black text-xl text-zinc-300 uppercase">{prod.category}</span>
                  )}

                  {/* 90-Day Low Stamp */}
                  {prod.is_lowest_in_90_days && (
                    <span className="absolute bottom-2 left-2 bg-black text-[#ccff00] text-[10px] font-black px-2 py-0.5 border border-black uppercase">
                      ★ RECORD LOW
                    </span>
                  )}
                </div>

                {/* Details */}
                <div className="flex-1 flex flex-col justify-between">
                  <div>
                    <span className="text-[11px] font-black uppercase text-zinc-700 bg-white/70 px-2 py-0.5 border border-black inline-block mb-2">
                      {prod.brand || prod.category}
                    </span>
                    <Link
                      href={`/products/${prod.canonical_slug || prod.id}`}
                      className="block font-black text-base uppercase leading-tight line-clamp-2 hover:underline mb-3"
                    >
                      {prod.title}
                    </Link>
                  </div>

                  {/* Pricing Bar */}
                  <div className="pt-3 border-t-3 border-black flex items-baseline justify-between mt-auto">
                    <div>
                      <div className="font-black text-2xl tracking-tight text-black">
                        {currencySymbol}{prod.best_price ? prod.best_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "N/A"}
                      </div>
                      {originalPrice && originalPrice > (prod.best_price || 0) && (
                        <div className="line-through text-xs font-bold text-zinc-600">
                          {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </div>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => onQuickView(prod.id)}
                      className="bg-black hover:bg-[#ccff00] text-white hover:text-black font-black text-xs px-3 py-2 border-2 border-black transition-colors uppercase"
                    >
                      VIEW
                    </button>
                  </div>
                </div>
              </div>
            );
          })
        ) : (
          <div className="col-span-full bg-white border-4 border-black p-12 text-center shadow-[6px_6px_0px_#000]">
            <h3 className="font-black text-xl uppercase mb-2">ZERO DEALS MATCHED</h3>
            <p className="font-bold text-sm text-zinc-600 mb-4">Try relaxing your search terms or tracking a new URL.</p>
          </div>
        )}
      </div>
    </div>
  );
}
