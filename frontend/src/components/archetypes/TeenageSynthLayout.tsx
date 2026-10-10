"use client";

import React, { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { Sliders, Volume2, Eye, RefreshCw, Disc, Radio, Search } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";
import { getOptimizedImageUrl } from "@/lib/api";

export function TeenageSynthLayout({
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
  const [knobRotation, setKnobRotation] = useState<Record<number, number>>({});

  const handleKnobClick = (id: number) => {
    setKnobRotation((prev) => ({
      ...prev,
      [id]: ((prev[id] || 0) + 45) % 360,
    }));
  };

  return (
    <div className="w-full bg-[#1c1c1f] text-[#d6d6d6] p-6 sm:p-8 rounded-3xl border-2 border-[#333338] shadow-2xl font-mono">
      {/* Synth Chassis Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 mb-8 border-b-2 border-[#2c2c30]">
        <div className="flex items-center gap-4">
          {/* Hardware screw */}
          <div className="w-3.5 h-3.5 rounded-full bg-[#38383e] border border-[#52525a] flex items-center justify-center text-[8px] text-zinc-500 font-bold select-none">
            +
          </div>
          <div>
            <div className="text-[10px] text-[#ff5500] font-bold tracking-widest uppercase flex items-center gap-1.5">
              <Radio className="w-3 h-3 text-[#ff5500]" />
              TE-PH-01 // FIELD ARBITRAGE UNIT
            </div>
            <h1 className="text-2xl sm:text-3xl font-black text-white tracking-tight">
              MODULAR PRICE ENGINE
            </h1>
          </div>
        </div>

        {/* 7-Segment Status Bar */}
        <div className="flex items-center gap-3">
          <div className="bg-[#121214] border border-[#2b2b30] px-4 py-2 rounded-xl text-center">
            <span className="text-[9px] text-zinc-500 uppercase block">ACTIVE PATCHES</span>
            <span className="text-emerald-400 font-bold text-sm tracking-wider">
              {String(products.length).padStart(3, "0")}
            </span>
          </div>

          <button
            type="button"
            onClick={onRefresh}
            className="p-3 bg-[#2a2a2f] hover:bg-[#ff5500] hover:text-black text-zinc-300 rounded-xl border border-[#3e3e46] transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? "animate-spin" : ""}`} />
          </button>

          <div className="w-3.5 h-3.5 rounded-full bg-[#38383e] border border-[#52525a] flex items-center justify-center text-[8px] text-zinc-500 font-bold select-none">
            +
          </div>
        </div>
      </div>

      {/* Synth Controls Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center gap-4 mb-8">
        <form onSubmit={onSearchSubmit} className="flex-1 flex gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="SEARCH FREQUENCY / ITEM..."
              className="w-full bg-[#121214] border border-[#333338] px-4 py-2.5 rounded-xl text-xs text-white placeholder-zinc-600 focus:outline-none focus:border-[#ff5500]"
            />
          </div>
          <button
            type="submit"
            className="px-5 py-2.5 bg-[#ff5500] hover:bg-[#e04b00] text-black font-black text-xs rounded-xl uppercase transition-colors"
          >
            MODULATE
          </button>
        </form>

        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as any)}
          className="bg-[#121214] border border-[#333338] px-4 py-2.5 rounded-xl text-xs font-bold text-zinc-300 focus:outline-none cursor-pointer"
        >
          <option value="default">PARAM: FEATURED</option>
          <option value="discount">PARAM: DISCOUNT %</option>
          <option value="price_asc">PARAM: LOW FREQ</option>
          <option value="price_desc">PARAM: HIGH FREQ</option>
        </select>
      </div>

      {/* Sound Module Selector Keys */}
      <div className="flex items-center gap-2 overflow-x-auto pb-4 mb-8 no-scrollbar">
        {categories.map((cat, idx) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-1.5 rounded-lg text-[11px] font-bold uppercase transition-all flex items-center gap-1.5 ${
                isSelected
                  ? "bg-[#ff5500] text-black shadow-md shadow-[#ff5500]/20"
                  : "bg-[#25252a] text-zinc-400 border border-[#333338] hover:text-white"
              }`}
            >
              <span className="w-1.5 h-1.5 rounded-full bg-current opacity-70" />
              <span>{cat}</span>
            </button>
          );
        })}
      </div>

      {/* Eurorack Synthesizer Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {products.map((prod) => {
          const imgUrl = getOptimizedImageUrl(prod.image_url);
          const originalPrice = prod.original_price_converted || prod.original_price;
          const rotation = knobRotation[prod.id] || (prod.id * 35) % 270;

          return (
            <div
              key={prod.id}
              className="bg-[#242429] rounded-2xl p-4 border border-[#38383f] flex flex-col justify-between relative group hover:border-[#ff5500]/60 transition-colors"
            >
              {/* Corner screws */}
              <div className="flex justify-between items-center text-[7px] text-zinc-600 mb-2">
                <span>(+) CH-0{prod.id % 9 + 1}</span>
                <span>TE-OP (+)</span>
              </div>

              {/* Module Screen */}
              <div className="relative aspect-square w-full bg-[#151518] rounded-xl border border-[#2e2e34] p-3 flex items-center justify-center mb-4 overflow-hidden">
                {imgUrl ? (
                  <Image
                    src={imgUrl}
                    alt={prod.title}
                    fill
                    sizes="250px"
                    className="object-contain p-2"
                    unoptimized
                  />
                ) : (
                  <span className="text-zinc-600 text-xs uppercase">{prod.category}</span>
                )}

                {/* Jack socket visual */}
                <div className="absolute bottom-2 right-2 w-4 h-4 rounded-full bg-[#2a2a30] border-2 border-[#121214] shadow-inner" />
              </div>

              {/* Module Info */}
              <div>
                <span className="text-[10px] text-[#ff5500] font-bold uppercase block">
                  {prod.brand || prod.category}
                </span>
                <Link
                  href={`/products/${prod.canonical_slug || prod.id}`}
                  className="font-bold text-xs text-white line-clamp-1 hover:text-[#ff5500] transition-colors mb-3 block"
                >
                  {prod.title}
                </Link>
              </div>

              {/* Hardware Knob & 7-Segment Price Display */}
              <div className="pt-3 border-t border-[#333338] flex items-center justify-between">
                {/* 7-Segment Digital Display */}
                <div className="bg-[#101012] border border-[#2a2a30] px-2.5 py-1 rounded text-emerald-400 font-bold text-sm tracking-widest">
                  {currencySymbol}{prod.best_price?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                </div>

                {/* Tactile Rotary Knob Graphic */}
                <button
                  type="button"
                  onClick={() => handleKnobClick(prod.id)}
                  title="Tune parameter"
                  className="relative w-8 h-8 rounded-full bg-[#35353d] border-2 border-[#50505a] flex items-center justify-center shadow cursor-pointer transition-transform"
                  style={{ transform: `rotate(${rotation}deg)` }}
                >
                  <div className="w-1 h-3 bg-[#ff5500] rounded-full absolute top-1" />
                </button>

                <button
                  type="button"
                  onClick={() => onQuickView(prod.id)}
                  className="p-1.5 rounded-lg bg-[#2e2e34] hover:bg-[#ff5500] hover:text-black text-zinc-300 text-xs transition-colors"
                >
                  <Eye className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
