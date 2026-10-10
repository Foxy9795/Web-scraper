"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Crosshair, ShieldAlert, Eye, RefreshCw, Radio, Terminal, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function TokyoCyberpunkLayout({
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
    <div className="w-full bg-[#050508] text-white p-6 sm:p-8 rounded-2xl border border-[#00f0ff]/30 shadow-[0_0_50px_rgba(0,240,255,0.08)] font-mono">
      {/* Cyber HUD Header with Chamfered Corners */}
      <div className="relative border-b-2 border-[#00f0ff]/40 pb-6 mb-8 flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div>
          <div className="flex items-center gap-2 text-[11px] text-[#ff003c] font-black tracking-widest uppercase mb-1">
            <span className="w-2 h-2 bg-[#ff003c] animate-ping rounded-full inline-block" />
            <span>NEO-TOKYO SECTOR 07 // 監視プロトコル</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-black tracking-tight text-white flex items-center gap-3">
            <span>PRICEHOUND</span>
            <span className="text-[#00f0ff] text-xl font-normal tracking-widest">{"// HUD_V9"}</span>
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Targeting 850 live commercial nodes. Automated telemetry active.
          </p>
        </div>

        {/* Tactical Telemetry Badge */}
        <div className="flex items-center gap-3">
          <div className="bg-[#00f0ff]/10 border border-[#00f0ff]/40 px-4 py-2 text-right">
            <div className="text-[10px] text-[#00f0ff] uppercase tracking-widest">TARGET ACQUISITIONS</div>
            <div className="text-xl font-black text-white">{products.length} NODES</div>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            className="p-3 bg-[#00f0ff]/20 hover:bg-[#00f0ff] hover:text-black text-[#00f0ff] border border-[#00f0ff] transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {/* Cyberpunk Search & Targeting Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="flex-1 flex gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="SCAN TARGET SIGNATURE..."
              className="w-full bg-[#0a0a10] border border-[#00f0ff]/40 px-4 py-2.5 text-xs text-[#00f0ff] placeholder-zinc-600 focus:outline-none focus:border-[#ff003c]"
            />
          </div>
          <button
            type="submit"
            className="px-6 py-2.5 bg-[#00f0ff] hover:bg-[#ff003c] text-black font-black text-xs uppercase tracking-wider transition-colors"
          >
            TARGET
          </button>
        </form>

        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as any)}
          className="bg-[#0a0a10] border border-[#00f0ff]/40 px-4 py-2.5 text-xs text-zinc-300 focus:outline-none cursor-pointer"
        >
          <option value="default">SORT: THREAT_LEVEL</option>
          <option value="discount">SORT: MAX_DEFLATION</option>
          <option value="price_asc">SORT: MIN_CREDITS</option>
          <option value="price_desc">SORT: MAX_CREDITS</option>
        </select>
      </div>

      {/* Category Pills with Angled Cuts */}
      <div className="flex items-center gap-2 overflow-x-auto pb-4 mb-8 no-scrollbar">
        {categories.map((cat) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-4 py-1.5 text-xs font-bold uppercase transition-all tracking-wider ${
                isSelected
                  ? "bg-[#ff003c] text-white shadow-[0_0_15px_rgba(255,0,60,0.5)]"
                  : "bg-[#0c0c14] text-[#00f0ff] border border-[#00f0ff]/30 hover:border-[#00f0ff]"
              }`}
            >
              {"//"}{cat}
            </button>
          );
        })}
      </div>

      {/* Chamfered Tactical Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {products.map((prod) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;
          const discount = prod.discount_percent || 0;

          return (
            <div
              key={prod.id}
              className="relative p-5 bg-[#0a0a12] border border-[#00f0ff]/30 hover:border-[#ff003c] transition-all flex flex-col justify-between group"
              style={{
                clipPath: "polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px))",
              }}
            >
              {/* Corner reticle brackets */}
              <div className="flex justify-between items-center text-[8px] text-[#00f0ff]/60 uppercase mb-2">
                <span>[LOCK: ACQUIRED]</span>
                <span className="text-[#ff003c]">TRK-0{prod.id}</span>
              </div>

              {/* Target Image Frame */}
              <div className="relative aspect-square w-full bg-[#040407] border border-[#00f0ff]/20 mb-4 p-4 flex items-center justify-center overflow-hidden">
                {imgUrl ? (
                  <Image
                    src={imgUrl}
                    alt={prod.title}
                    fill
                    sizes="250px"
                    className="object-contain p-2 group-hover:scale-105 transition-transform"
                    unoptimized
                  />
                ) : (
                  <span className="text-zinc-600 text-xs uppercase">{prod.category}</span>
                )}

                {/* Crosshair indicator in center */}
                <Crosshair className="absolute w-8 h-8 text-[#00f0ff]/20 pointer-events-none group-hover:text-[#ff003c]/40 transition-colors" />

                {discount > 0 && (
                  <div className="absolute top-2 left-2 bg-[#ff003c] text-white text-[10px] font-black px-2 py-0.5">
                    -{Math.round(discount)}%
                  </div>
                )}
              </div>

              {/* Data Specs */}
              <div>
                <span className="text-[10px] text-[#00f0ff] uppercase block font-bold">
                  {prod.brand || prod.category}
                </span>
                <Link
                  href={`/products/${prod.canonical_slug || prod.id}`}
                  className="font-bold text-xs text-white line-clamp-1 hover:text-[#00f0ff] transition-colors mb-3 block"
                >
                  {prod.title}
                </Link>
              </div>

              {/* Credits & Action */}
              <div className="pt-3 border-t border-[#00f0ff]/20 flex items-baseline justify-between mt-auto">
                <div>
                  <div className="text-lg font-black text-white">
                    {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </div>
                  {originalPrice && (
                    <div className="line-through text-[10px] text-zinc-500">
                      {currencySymbol}{originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => onQuickView(prod.id)}
                  className="px-3 py-1 bg-[#00f0ff]/10 hover:bg-[#00f0ff] hover:text-black text-[#00f0ff] border border-[#00f0ff]/40 text-[10px] font-bold transition-colors"
                >
                  TARGET_INSPECT
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
