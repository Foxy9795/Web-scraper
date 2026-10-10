"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { BookOpen, Newspaper, Eye, RefreshCw, Stamp, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function SwissEditorialLayout({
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
  const featuredProduct = products[0];
  const regularProducts = products.slice(1);

  return (
    <div className="w-full bg-[#f8f6f0] text-[#1c1b18] p-6 sm:p-10 rounded-2xl border border-[#ded8c9] shadow-sm font-serif">
      {/* 1. Classic Broadsheet Masthead */}
      <header className="border-b-2 border-black pb-4 mb-6 text-center">
        <div className="flex items-center justify-between text-[11px] font-sans uppercase tracking-widest text-zinc-600 border-b border-zinc-300 pb-2 mb-3">
          <span>VOL. XIV // NO. 28</span>
          <span className="font-bold">THE PRICEHOUND DISPATCH</span>
          <span>850 RETAILERS AUDITED IN REAL TIME</span>
        </div>
        <h1 className="text-4xl sm:text-6xl md:text-7xl font-extrabold tracking-tight text-[#1c1b18] uppercase font-serif">
          The Arbitrage Gazette
        </h1>
        <p className="text-xs sm:text-sm italic text-zinc-700 mt-2 font-serif">
          &ldquo;All the verifiable discounts fit to track, scraped without fear or commercial favor.&rdquo;
        </p>
      </header>

      {/* 2. Editorial Search & Categorical Index */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 py-3 border-y border-zinc-300 mb-8 font-sans text-xs">
        <form onSubmit={onSearchSubmit} className="flex-1 flex gap-2 max-w-lg">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search the archive by product title or brand..."
            className="flex-1 bg-white border border-zinc-300 px-3 py-1.5 rounded-none font-sans text-xs placeholder-zinc-400 focus:outline-none focus:border-black"
          />
          <button
            type="submit"
            className="bg-[#1c1b18] hover:bg-black text-[#f8f6f0] px-4 py-1.5 font-bold uppercase tracking-wider text-[11px]"
          >
            Inquire
          </button>
        </form>

        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar">
          {categories.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1 text-[11px] uppercase tracking-wider font-semibold transition-all ${
                  isSelected
                    ? "bg-[#1c1b18] text-[#f8f6f0]"
                    : "text-zinc-700 hover:text-black hover:underline"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* 3. Front Page Lead Story (If products exist) */}
      {featuredProduct && (
        <section className="border-b-2 border-zinc-300 pb-8 mb-8">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            <div className="lg:col-span-7 space-y-3">
              <div className="inline-flex items-center gap-2 px-2.5 py-0.5 border border-red-700 text-red-700 text-[10px] font-sans font-bold uppercase tracking-widest">
                [ EDITORIAL LEAD: LOWEST PRICE DISCOVERY ]
              </div>
              <h2 className="text-2xl sm:text-4xl font-extrabold text-[#1c1b18] leading-tight">
                <Link
                  href={`/products/${featuredProduct.canonical_slug || featuredProduct.id}`}
                  className="hover:underline"
                >
                  {featuredProduct.title}
                </Link>
              </h2>
              <p className="text-sm text-zinc-700 leading-relaxed font-serif">
                Direct market telemetry confirms a significant price contraction for {featuredProduct.title}. Scraped across active commerce nodes, verified against 90-day historic highs with zero sponsored distortion.
              </p>
              <div className="flex items-baseline gap-4 pt-2 font-sans">
                <span className="text-3xl font-black text-[#1c1b18]">
                  {currencySymbol}{featuredProduct.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                </span>
                {featuredProduct.original_price && (
                  <span className="line-through text-sm text-zinc-500">
                    MSRP: {currencySymbol}{featuredProduct.original_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </span>
                )}
                {featuredProduct.discount_percent > 0 && (
                  <span className="text-xs font-bold text-red-800 bg-red-100 px-2 py-0.5 border border-red-200">
                    -{Math.round(featuredProduct.discount_percent)}% Verified Deflation
                  </span>
                )}
              </div>
            </div>

            <div className="lg:col-span-5 bg-white border border-zinc-300 p-6 flex flex-col items-center justify-center relative">
              <div className="relative w-48 h-48">
                {featuredProduct.image_url ? (
                  <Image
                    src={getOptimizedImageUrl(featuredProduct.image_url)}
                    alt={featuredProduct.title}
                    fill
                    sizes="200px"
                    className="object-contain"
                    unoptimized
                  />
                ) : null}
              </div>
              <span className="text-[10px] font-sans text-zinc-500 italic mt-3">
                Fig. 1.0 — Visual confirmation via retailer CDN
              </span>
            </div>
          </div>
        </section>
      )}

      {/* 4. Multi-Column Broadsheet Catalog Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
        {regularProducts.map((prod, idx) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;

          return (
            <article
              key={prod.id}
              className="border-b md:border-b-0 md:border-r border-zinc-300 pr-0 md:pr-6 pb-6 flex flex-col justify-between last:border-r-0"
            >
              <div>
                <div className="flex items-center justify-between text-[10px] font-sans uppercase tracking-widest text-zinc-500 mb-1">
                  <span>DISPATCH #{idx + 2}</span>
                  <span className="font-bold text-zinc-800">{prod.brand || prod.category}</span>
                </div>

                <h3 className="text-lg font-bold leading-snug mb-2 text-[#1c1b18]">
                  <Link
                    href={`/products/${prod.canonical_slug || prod.id}`}
                    className="hover:underline"
                  >
                    {prod.title}
                  </Link>
                </h3>

                <div className="relative aspect-video w-full bg-white border border-zinc-200 mb-3 flex items-center justify-center p-2">
                  {imgUrl ? (
                    <Image
                      src={imgUrl}
                      alt={prod.title}
                      fill
                      sizes="300px"
                      className="object-contain p-2"
                      unoptimized
                    />
                  ) : (
                    <span className="text-xs font-sans text-zinc-400 uppercase">{prod.category}</span>
                  )}
                </div>

                {/* Dotted leader lines */}
                <div className="flex items-center justify-between text-xs font-sans text-zinc-600 mb-1">
                  <span>Retail Price</span>
                  <span className="flex-1 mx-2 border-b border-dotted border-zinc-400" />
                  <span className="font-bold text-[#1c1b18]">
                    {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </span>
                </div>
                {originalPrice && (
                  <div className="flex items-center justify-between text-xs font-sans text-zinc-500 mb-3">
                    <span>Historic High</span>
                    <span className="flex-1 mx-2 border-b border-dotted border-zinc-400" />
                    <span className="line-through">
                      {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-zinc-200 mt-3 font-sans text-xs">
                {prod.discount_percent > 0 ? (
                  <span className="font-bold text-red-700">
                    -{Math.round(prod.discount_percent)}% Margin
                  </span>
                ) : (
                  <span className="text-zinc-500">Regular Quote</span>
                )}
                <button
                  type="button"
                  onClick={() => onQuickView(prod.id)}
                  className="font-bold hover:underline uppercase text-[10px] tracking-wider text-zinc-900"
                >
                  Inspect Article &rarr;
                </button>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
