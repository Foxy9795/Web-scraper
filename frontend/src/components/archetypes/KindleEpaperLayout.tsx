"use client";

import React, { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { BatteryMedium, RefreshCw, Eye, BookOpen, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function KindleEpaperLayout({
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
  const [isRefreshingFlash, setIsRefreshingFlash] = useState(false);

  const triggerEinkFlash = () => {
    setIsRefreshingFlash(true);
    setTimeout(() => {
      setIsRefreshingFlash(false);
      onRefresh();
    }, 400);
  };

  return (
    <div
      className={`w-full bg-[#f4f3ef] text-[#111111] p-6 sm:p-10 rounded-2xl border-4 border-[#2b2b2b] shadow-md font-serif transition-colors duration-200 ${
        isRefreshingFlash ? "invert" : ""
      }`}
    >
      {/* E-Ink Top Status Header */}
      <div className="flex items-center justify-between border-b-2 border-black pb-3 mb-6 font-sans text-xs">
        <div className="flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-black" />
          <span className="font-bold tracking-widest uppercase">KINDLE E-PAPER // 300 DPI</span>
        </div>

        <div className="flex items-center gap-4">
          <span className="text-zinc-600">PAGE 1 OF {Math.max(1, Math.ceil(products.length / 8))}</span>
          <div className="flex items-center gap-1">
            <BatteryMedium className="w-4 h-4" />
            <span className="font-mono font-bold">98%</span>
          </div>
          <button
            type="button"
            onClick={triggerEinkFlash}
            title="E-Ink Screen Refresh Flash"
            className="px-2 py-0.5 border border-black hover:bg-black hover:text-white font-sans text-[10px] uppercase font-bold transition-colors"
          >
            [REFRESH SCREEN]
          </button>
        </div>
      </div>

      {/* Title & E-Book Index Header */}
      <div className="mb-6">
        <h1 className="text-3xl sm:text-4xl font-extrabold text-black tracking-tight mb-1">
          Catalog Index &amp; Price Ledger
        </h1>
        <p className="text-xs text-zinc-600 font-sans">
          Zero backlighting • Unmodified retailer scrape records • High-contrast typographic rendering
        </p>
      </div>

      {/* Monospaced E-Ink Search & Categories */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 pb-4 mb-6 border-b border-black font-sans text-xs">
        <form onSubmit={onSearchSubmit} className="flex-1 max-w-md flex gap-2">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search index keywords..."
            className="flex-1 bg-transparent border-2 border-black px-3 py-1.5 font-serif text-sm placeholder-zinc-500 focus:outline-none"
          />
          <button
            type="submit"
            className="px-4 py-1.5 bg-black text-white font-bold uppercase text-xs"
          >
            Find
          </button>
        </form>

        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
          {categories.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1 text-xs border border-black uppercase font-bold transition-colors ${
                  isSelected ? "bg-black text-white" : "bg-transparent text-black hover:bg-zinc-200"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* High-Contrast E-Paper Card Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        {products.map((prod, idx) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;

          return (
            <div
              key={prod.id}
              className="bg-white border-2 border-black p-4 flex flex-col justify-between"
            >
              <div>
                {/* Image in Pure Grayscale */}
                <div className="relative aspect-square w-full bg-[#f4f3ef] border border-black mb-3 p-3 flex items-center justify-center grayscale contrast-125 overflow-hidden">
                  {imgUrl ? (
                    <Image
                      src={imgUrl}
                      alt={prod.title}
                      fill
                      sizes="200px"
                      className="object-contain p-2"
                      unoptimized
                    />
                  ) : (
                    <span className="text-zinc-500 text-xs uppercase font-sans font-bold">{prod.category}</span>
                  )}

                  {prod.discount_percent > 0 && (
                    <div className="absolute top-2 right-2 bg-black text-white text-[10px] font-sans font-black px-2 py-0.5">
                      -{Math.round(prod.discount_percent)}%
                    </div>
                  )}
                </div>

                <span className="text-[10px] font-sans uppercase font-bold text-zinc-600 block mb-1">
                  §{idx + 1}. {prod.brand || prod.category}
                </span>

                <Link
                  href={`/products/${prod.canonical_slug || prod.id}`}
                  className="font-bold text-sm text-black line-clamp-2 hover:underline mb-2 block"
                >
                  {prod.title}
                </Link>
              </div>

              {/* Price Row */}
              <div className="pt-2 border-t border-black flex items-baseline justify-between mt-auto font-sans">
                <div>
                  <span className="text-lg font-black text-black">
                    {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </span>
                  {originalPrice && (
                    <span className="line-through text-xs text-zinc-500 ml-2">
                      {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => onQuickView(prod.id)}
                  className="text-xs font-bold underline hover:no-underline uppercase"
                >
                  Read &gt;
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
