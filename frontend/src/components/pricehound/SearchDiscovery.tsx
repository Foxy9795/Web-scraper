"use client";

import React from "react";
import { Search, X, SlidersHorizontal, Sparkles } from "lucide-react";

interface SearchDiscoveryProps {
  query: string;
  setQuery: (q: string) => void;
  selectedCategory: string;
  setSelectedCategory: (cat: string) => void;
  count: number;
}

const CATEGORIES = [
  "All",
  "Audio",
  "Laptops",
  "Footwear",
  "GPUs",
  "Cameras",
  "Appliances",
  "40%+ Drops",
];

export const SearchDiscovery: React.FC<SearchDiscoveryProps> = ({
  query,
  setQuery,
  selectedCategory,
  setSelectedCategory,
  count,
}) => {
  return (
    <section className="relative mx-auto max-w-[1440px] px-4 sm:px-6 lg:px-8 pt-16">
      <div className="flex flex-col items-center">
        {/* Floating Pill Search Bar */}
        <div className="relative w-full max-w-2xl">
          <div className="relative flex items-center rounded-full border border-white/15 bg-[#121318]/90 p-2 pl-5 shadow-[0_20px_50px_-15px_rgba(0,0,0,0.8)] backdrop-blur-2xl transition-all focus-within:border-emerald-400/60 focus-within:shadow-[0_20px_50px_-10px_rgba(16,185,129,0.2)]">
            <Search className="h-5 w-5 text-slate-400 shrink-0" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search 850 stores for MacBooks, Sony WH-1000XM5, RTX 4090..."
              className="w-full bg-transparent px-3 text-sm font-medium text-white placeholder-slate-500 focus:outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                className="mr-2 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            )}
            <div className="flex items-center gap-1 rounded-full bg-white/[0.06] px-3 py-1.5 text-xs font-semibold text-slate-300 shrink-0 border border-white/10">
              <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
              <span>{count} Drops</span>
            </div>
          </div>
        </div>

        {/* Quick Category Filter Pills */}
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
          {CATEGORIES.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`rounded-full px-4 py-2 text-xs font-semibold transition-all ${
                  isSelected
                    ? "bg-white text-black shadow-md scale-105"
                    : "border border-white/10 bg-white/[0.03] text-slate-300 hover:border-white/20 hover:bg-white/[0.07] hover:text-white"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
};
