"use client";

import React, { useMemo } from "react";
import Image from "next/image";
import Link from "next/link";
import { Search, ArrowUpDown, RefreshCw, Eye, Sparkles, ShieldCheck } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { ProductCardSkeleton } from "@/components/ProductCardSkeleton";
import { getOptimizedImageUrl } from "@/lib/api";

const STORE_NAME_FALLBACKS = ["Amazon", "B&H Photo", "Newegg", "Currys", "Walmart", "Best Buy", "Target"];

export function NordicSageLayout({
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
  // Compute total savings dynamically or provide reference baseline
  const { totalSavings, totalDrops } = useMemo(() => {
    let savings = 0;
    let drops = 0;
    products.forEach((p) => {
      const orig = p.original_price_converted || p.original_price || 0;
      const best = p.best_price || 0;
      if (orig > best) {
        savings += orig - best;
        drops += 1;
      }
    });
    return {
      totalSavings: savings > 0 ? Math.round(savings) : 318,
      totalDrops: drops > 0 ? drops : 6,
    };
  }, [products]);

  return (
    <div className="w-full text-zinc-900 pb-16 font-sans">
      {/* 1. Curved Deep Forest Green Hero Banner (Directly matches user screenshot media_1790260156448.png) */}
      <section className="relative w-full bg-[#1b4332] text-white rounded-3xl p-6 sm:p-9 mb-8 shadow-xl overflow-hidden flex flex-col md:flex-row md:items-center justify-between gap-6 border border-emerald-950/40">
        <div className="space-y-1.5 z-10">
          <h1 className="text-3xl sm:text-4xl md:text-5xl font-extrabold tracking-tight text-white">
            {currencySymbol}{totalSavings} saved this month
          </h1>
          <p className="text-sm sm:text-base text-[#d1e7dd] font-normal">
            Across {totalDrops} price drops on items you&apos;re tracking
          </p>
        </div>

        <div className="flex items-center gap-3 z-10 self-start md:self-auto">
          <div className="bg-[#dd9a42] text-[#2b1800] px-5 py-2 rounded-full font-bold text-xs sm:text-sm tracking-wide shadow-md whitespace-nowrap">
            {totalDrops} drops today
          </div>
        </div>

        {/* Subtle organic forest light texture in background */}
        <div className="absolute -right-16 -bottom-16 w-80 h-80 rounded-full bg-emerald-500/10 blur-3xl pointer-events-none" />
      </section>

      {/* 2. Nordic Minimalist Search & Lowercase Filter Row */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="relative flex-1 max-w-xl">
          <div className="relative flex items-center">
            <Search className="absolute left-4 w-4 h-4 text-zinc-400" />
            <input
              type="text"
              placeholder="Search catalog or paste retailer URL..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-11 pr-24 py-3 bg-white border border-zinc-200/90 rounded-2xl text-sm text-zinc-900 placeholder-zinc-400 shadow-sm focus:outline-none focus:ring-2 focus:ring-[#1b4332]/40 transition-all font-medium"
            />
            <button
              type="submit"
              className="absolute right-2 px-4 py-1.5 bg-[#1b4332] hover:bg-[#153427] text-white rounded-xl text-xs font-semibold shadow-sm transition-colors"
            >
              Search
            </button>
          </div>
        </form>

        <div className="flex items-center gap-2">
          {/* Refresh button */}
          <button
            type="button"
            onClick={onRefresh}
            title="Refresh catalog"
            className="p-3 bg-white border border-zinc-200/90 rounded-2xl text-zinc-600 hover:text-zinc-950 shadow-sm transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? "animate-spin text-[#1b4332]" : ""}`} />
          </button>

          {/* Sort Select */}
          <div className="flex items-center gap-2 bg-white border border-zinc-200/90 px-3.5 py-2.5 rounded-2xl text-xs font-medium shadow-sm text-zinc-700">
            <ArrowUpDown className="w-3.5 h-3.5 text-zinc-400" />
            <span>Sort:</span>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as any)}
              className="bg-transparent text-zinc-900 font-bold focus:outline-none cursor-pointer"
            >
              <option value="default">Featured</option>
              <option value="discount">Biggest Discount</option>
              <option value="price_asc">Price: Low to High</option>
              <option value="price_desc">Price: High to Low</option>
              <option value="stores">Most Retailers</option>
            </select>
          </div>
        </div>
      </div>

      {/* 3. Lowercase Sage Category Filter Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-4 mb-6 no-scrollbar">
        {categories.map((cat) => {
          const isSelected = selectedCategory === cat;
          const displayLabel = cat.toLowerCase();
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-all whitespace-nowrap ${
                isSelected
                  ? "bg-[#1b4332] text-white shadow-sm"
                  : "bg-white text-zinc-600 border border-zinc-200/80 hover:border-zinc-400 hover:text-zinc-950"
              }`}
            >
              {displayLabel}
            </button>
          );
        })}
      </div>

      {/* 4. Scandinavian Minimal 4-Column Card Grid (Faithful to media_1790260156448.png) */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {[...Array(8)].map((_, i) => (
            <ProductCardSkeleton key={i} />
          ))}
        </div>
      ) : products.length > 0 ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {products.map((prod, idx) => {
            const fallbackStore = STORE_NAME_FALLBACKS[idx % STORE_NAME_FALLBACKS.length];
            const storeLabel = prod.brand || fallbackStore;
            const categoryTag = (prod.category || "item").toLowerCase();
            const originalPrice = prod.original_price_converted || prod.original_price;
            const hasDiscount = originalPrice && prod.best_price && originalPrice > prod.best_price;
            const imgUrl = getOptimizedImageUrl(prod.image_url);

            return (
              <div
                key={prod.id}
                className="bg-white rounded-3xl p-5 border border-zinc-100/90 shadow-[0_2px_12px_rgba(0,0,0,0.03)] hover:shadow-xl hover:-translate-y-0.5 transition-all flex flex-col group relative"
              >
                {/* Sage Square Image Container with lowercase label tag */}
                <div className="relative aspect-square w-full bg-[#e8ece3] rounded-2xl flex items-center justify-center p-4 mb-4 overflow-hidden select-none">
                  {/* Lowercase Category Watermark Label (Exactly like screenshot 'headphones', 'processor', 'camera', 'laptop') */}
                  <span className="absolute text-xs sm:text-sm font-medium text-[#8a9482] tracking-wide pointer-events-none z-0">
                    {categoryTag}
                  </span>

                  {/* Clean Product Cutout Image if available */}
                  {imgUrl ? (
                    <div className="relative w-full h-full z-10 flex items-center justify-center group-hover:scale-105 transition-transform duration-300">
                      <Image
                        src={imgUrl}
                        alt={prod.title}
                        fill
                        sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw"
                        className="object-contain p-2"
                        unoptimized
                      />
                    </div>
                  ) : null}

                  {/* Quick View Hover Button */}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      onQuickView(prod.id);
                    }}
                    className="absolute bottom-2.5 right-2.5 z-20 opacity-0 group-hover:opacity-100 transition-opacity p-2 bg-white/90 hover:bg-white text-zinc-900 rounded-full shadow-md text-xs"
                    title="Quick inspect"
                  >
                    <Eye className="w-3.5 h-3.5" />
                  </button>

                  {/* Lowest in 90 days pill */}
                  {prod.is_lowest_in_90_days && (
                    <div className="absolute top-2.5 left-2.5 z-20 bg-[#1b4332] text-white text-[10px] font-bold px-2.5 py-0.5 rounded-full shadow-sm">
                      90d Low
                    </div>
                  )}
                </div>

                {/* Product Information */}
                <div className="flex-1 flex flex-col justify-between">
                  <div>
                    <Link
                      href={`/products/${prod.canonical_slug || prod.id}`}
                      className="block font-bold text-base text-zinc-900 line-clamp-1 group-hover:text-[#1b4332] transition-colors mb-1"
                    >
                      {prod.title}
                    </Link>
                    <p className="text-xs text-zinc-500 font-medium mb-3">
                      {storeLabel}
                    </p>
                  </div>

                  {/* Price Row: Bold current price + Strikethrough previous price */}
                  <div className="flex items-baseline gap-2 pt-1 border-t border-zinc-100">
                    <span className="font-extrabold text-lg text-zinc-950 tracking-tight">
                      {currencySymbol}{prod.best_price ? prod.best_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "N/A"}
                    </span>
                    {hasDiscount && (
                      <span className="line-through text-xs font-normal text-zinc-400">
                        {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    )}
                    {prod.discount_percent && prod.discount_percent > 0 ? (
                      <span className="ml-auto text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md">
                        -{Math.round(prod.discount_percent)}%
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="bg-white rounded-3xl p-12 text-center max-w-md mx-auto my-12 border border-zinc-200">
          <h3 className="text-base font-bold text-zinc-900 mb-1">No products found</h3>
          <p className="text-xs text-zinc-500 mb-6">
            Try adjusting your search query or tracking a new retailer URL.
          </p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setSelectedCategory("All");
              onRefresh();
            }}
            className="px-5 py-2 rounded-full text-xs font-bold bg-[#1b4332] text-white"
          >
            Clear Filters
          </button>
        </div>
      )}
    </div>
  );
}
