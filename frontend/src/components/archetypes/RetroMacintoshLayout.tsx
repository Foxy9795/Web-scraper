"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Folder, HardDrive, RefreshCw, Eye, Search, Monitor } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function RetroMacintoshLayout({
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
    <div className="w-full bg-[#c0c0c0] text-black p-4 sm:p-6 rounded-lg border-2 border-t-white border-l-white border-b-black border-r-black shadow-2xl font-mono">
      {/* 1995 Classic Mac Top Menu Bar */}
      <div className="bg-[#e0e0e0] border-b-2 border-black px-3 py-1 mb-4 flex items-center justify-between text-xs font-bold select-none">
        <div className="flex items-center gap-4">
          <span className="font-black text-sm"></span>
          <span className="hover:bg-black hover:text-white px-1.5 py-0.5 cursor-pointer">File</span>
          <span className="hover:bg-black hover:text-white px-1.5 py-0.5 cursor-pointer">Edit</span>
          <span className="hover:bg-black hover:text-white px-1.5 py-0.5 cursor-pointer">View</span>
          <span className="hover:bg-black hover:text-white px-1.5 py-0.5 cursor-pointer">Special</span>
        </div>
        <div className="flex items-center gap-2 text-[11px]">
          <span>PriceHound OS 7.5.3</span>
        </div>
      </div>

      {/* Main Window Frame with Pinstripe Header */}
      <div className="bg-[#e8e8e8] border-2 border-t-white border-l-white border-b-black border-r-black mb-6 shadow-md">
        {/* Pinstripe Window Title Bar */}
        <div className="bg-[#dcdcdc] border-b-2 border-black p-1.5 flex items-center justify-between">
          <div className="w-3.5 h-3.5 bg-white border border-black shadow-inner cursor-pointer" title="Close" />
          <div className="flex-1 mx-3 h-3 flex flex-col justify-between overflow-hidden">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="w-full h-[1px] bg-zinc-800" />
            ))}
          </div>
          <span className="font-bold text-xs uppercase px-2 bg-[#dcdcdc] border border-black shadow-sm">
            Arbitrage_Tracker_HD
          </span>
          <div className="flex-1 mx-3 h-3 flex flex-col justify-between overflow-hidden">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="w-full h-[1px] bg-zinc-800" />
            ))}
          </div>
          <div className="w-3.5 h-3.5 bg-white border border-black shadow-inner cursor-pointer" title="Zoom" />
        </div>

        {/* Window Content Toolbar */}
        <div className="p-4 border-b border-zinc-400 bg-[#dfdfdf] flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4 text-xs">
          <form onSubmit={onSearchSubmit} className="flex-1 max-w-md flex gap-2">
            <span className="self-center font-bold">Find:</span>
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search file name..."
              className="flex-1 bg-white border-2 border-t-black border-l-black border-b-white border-r-white px-2 py-1 text-xs focus:outline-none"
            />
            <button
              type="submit"
              className="px-3 py-1 bg-[#dcdcdc] border-2 border-t-white border-l-white border-b-black border-r-black font-bold active:border-t-black active:border-l-black active:border-b-white active:border-r-white"
            >
              Search
            </button>
          </form>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onRefresh}
              className="p-1.5 bg-[#dcdcdc] border-2 border-t-white border-l-white border-b-black border-r-black"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
            </button>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as any)}
              className="bg-[#dcdcdc] border-2 border-t-white border-l-white border-b-black border-r-black px-2 py-1 text-xs font-bold cursor-pointer"
            >
              <option value="default">By Name</option>
              <option value="discount">By Size (Discount)</option>
              <option value="price_asc">By Price (Low)</option>
              <option value="price_desc">By Price (High)</option>
            </select>
          </div>
        </div>

        {/* Desktop Folder Categories */}
        <div className="p-3 bg-[#e8e8e8] flex items-center gap-2 overflow-x-auto border-b border-zinc-400 no-scrollbar">
          {categories.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1 text-xs font-bold flex items-center gap-1.5 ${
                  isSelected
                    ? "bg-black text-white"
                    : "bg-[#dcdcdc] border-2 border-t-white border-l-white border-b-black border-r-black text-black hover:bg-zinc-300"
                }`}
              >
                <Folder className="w-3.5 h-3.5" />
                <span>{cat}</span>
              </button>
            );
          })}
        </div>

        {/* 1995 Desktop Icons Grid */}
        <div className="p-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6 bg-[#ffffff]">
          {products.map((prod) => {
            const imgUrl = getOptimizedImageUrl(prod.image_url);
            const originalPrice = prod.original_price_converted || prod.original_price;

            return (
              <div
                key={prod.id}
                className="bg-[#f0f0f0] border-2 border-t-white border-l-white border-b-black border-r-black p-3 flex flex-col justify-between shadow-sm"
              >
                <div>
                  <div className="relative aspect-square w-full bg-[#ffffff] border-2 border-t-black border-l-black border-b-white border-r-white p-3 mb-2 flex items-center justify-center overflow-hidden">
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
                      <HardDrive className="w-8 h-8 text-zinc-500" />
                    )}

                    {prod.discount_percent > 0 && (
                      <span className="absolute top-1 right-1 bg-black text-white text-[9px] font-black px-1.5 py-0.5">
                        -{Math.round(prod.discount_percent)}%
                      </span>
                    )}
                  </div>

                  <span className="text-[10px] text-zinc-600 block uppercase font-bold">
                    {prod.brand || prod.category}
                  </span>
                  <Link
                    href={`/products/${prod.canonical_slug || prod.id}`}
                    className="font-bold text-xs text-black line-clamp-2 hover:bg-black hover:text-white px-0.5 mb-2 block"
                  >
                    {prod.title}
                  </Link>
                </div>

                <div className="pt-2 border-t border-zinc-300 flex items-baseline justify-between mt-auto">
                  <div>
                    <span className="text-sm font-black text-black">
                      {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                    {originalPrice && (
                      <span className="line-through text-[10px] text-zinc-500 ml-1">
                        {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => onQuickView(prod.id)}
                    className="px-2 py-0.5 bg-[#dcdcdc] border-2 border-t-white border-l-white border-b-black border-r-black text-[10px] font-bold active:border-t-black active:border-l-black active:border-b-white active:border-r-white"
                  >
                    Open
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
