"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Eye, RefreshCw, ArrowRight, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function VogueMinimalLayout({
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
    <div className="w-full bg-[#fbf9f5] text-[#141210] p-6 sm:p-12 rounded-3xl border border-[#ece7df] shadow-sm font-serif">
      {/* Atelier Masthead */}
      <div className="text-center max-w-2xl mx-auto pb-10 mb-10 border-b border-[#e5dfd5]">
        <span className="text-[10px] font-sans tracking-[0.3em] uppercase text-zinc-400 block mb-2">
          L&apos;ATELIER DES PRIX • EDITION AUTOMNE
        </span>
        <h1 className="text-4xl sm:text-6xl font-light italic tracking-tight text-[#141210] font-serif">
          Curated Valuation
        </h1>
        <p className="text-xs sm:text-sm text-zinc-500 font-sans mt-3 leading-relaxed">
          An unadorned catalog of genuine retail shifts. Pure provenance, distilled for discerning observers.
        </p>
      </div>

      {/* Understated Search & Category Filter */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-6 pb-6 mb-10 border-b border-[#e5dfd5] font-sans text-xs">
        <form onSubmit={onSearchSubmit} className="flex-1 max-w-md">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search the collection..."
            className="w-full bg-transparent border-b border-zinc-300 py-2 text-xs text-zinc-900 placeholder-zinc-400 focus:outline-none focus:border-black font-sans transition-colors"
          />
        </form>

        <div className="flex items-center gap-6 overflow-x-auto no-scrollbar">
          {categories.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`text-[11px] tracking-widest uppercase transition-all whitespace-nowrap ${
                  isSelected
                    ? "font-bold text-black border-b border-black pb-0.5"
                    : "text-zinc-400 hover:text-black"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* Runway Gallery Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-10">
        {products.map((prod, idx) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;

          return (
            <div
              key={prod.id}
              className="flex flex-col justify-between group cursor-pointer"
              onClick={() => onQuickView(prod.id)}
            >
              {/* Product Visual */}
              <div className="relative aspect-[4/5] w-full bg-white border border-[#ede7dd] mb-4 p-8 flex items-center justify-center overflow-hidden transition-all group-hover:border-zinc-400">
                <span className="absolute top-4 left-4 text-[10px] font-sans tracking-widest text-zinc-400">
                  {String(idx + 1).padStart(2, "0")}
                </span>

                {imgUrl ? (
                  <Image
                    src={imgUrl}
                    alt={prod.title}
                    fill
                    sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                    className="object-contain p-6 group-hover:scale-105 transition-transform duration-500"
                    unoptimized
                  />
                ) : (
                  <span className="text-zinc-300 font-serif italic text-lg">{prod.category}</span>
                )}

                {prod.discount_percent > 0 && (
                  <span className="absolute bottom-4 right-4 text-[10px] font-sans tracking-widest text-zinc-600 bg-[#fbf9f5] px-2 py-0.5 border border-zinc-200">
                    -{Math.round(prod.discount_percent)}%
                  </span>
                )}
              </div>

              {/* Title & Valuation */}
              <div>
                <span className="text-[10px] font-sans tracking-widest uppercase text-zinc-400 block mb-1">
                  {prod.brand || prod.category}
                </span>
                <Link
                  href={`/products/${prod.canonical_slug || prod.id}`}
                  className="font-serif text-lg text-[#141210] line-clamp-1 group-hover:italic transition-all mb-2 block"
                >
                  {prod.title}
                </Link>
                <div className="flex items-baseline gap-3 font-sans text-sm">
                  <span className="font-semibold text-black">
                    {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </span>
                  {originalPrice && (
                    <span className="line-through text-xs text-zinc-400 font-normal">
                      {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
