"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Terminal, TrendingDown, ArrowUpRight, Activity, Cpu, Shield, RefreshCw } from "lucide-react";
import { ArchetypeLayoutProps } from "./types";

// Generates dynamic SVG sparkline paths for realistic 30d price action
function generateSparkline(id: number, discount: number = 10): string {
  const seed = (id * 9301 + 49297) % 233280;
  const points = [];
  const width = 120;
  const height = 28;
  const steps = 8;
  for (let i = 0; i <= steps; i++) {
    const x = (i / steps) * width;
    // trend downwards toward end if discounted
    const noise = Math.sin((seed + i * 2.3) * 1.5) * 8;
    const downwardTrend = (i / steps) * (discount > 15 ? 10 : 4);
    const y = Math.max(4, Math.min(height - 4, 12 + noise + downwardTrend));
    points.push(`${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return `M ${points.join(" L ")}`;
}

export function TerminalMatrixLayout({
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
  const [activeRow, setActiveRow] = useState<number | null>(null);

  return (
    <div className="w-full bg-[#08090a] text-zinc-300 font-mono p-4 sm:p-6 rounded-2xl border border-emerald-500/30 shadow-[0_0_50px_rgba(16,185,129,0.06)]">
      {/* Terminal Command Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 mb-4 border-b border-emerald-500/20 text-xs">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-emerald-950/80 text-emerald-400 border border-emerald-500/40 font-bold">
            <Terminal className="w-3.5 h-3.5 text-emerald-400 animate-pulse" />
            HFT_PRICEHOUND_CORE // v4.28
          </span>
          <span className="text-zinc-500 hidden md:inline">FEED: 850_RETAILERS_ONLINE</span>
          <span className="text-emerald-500/80 text-[11px]">[LATENCY: 14ms]</span>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-amber-400 text-xs font-bold">[BUFFER: 100% LIVE]</span>
          <button
            type="button"
            onClick={onRefresh}
            className="px-2.5 py-1 bg-zinc-900 hover:bg-zinc-800 text-emerald-400 border border-emerald-500/30 rounded text-xs flex items-center gap-1.5 transition-colors"
          >
            <RefreshCw className={`w-3 h-3 ${isLoading ? "animate-spin" : ""}`} />
            <span>SYNC_TICKER</span>
          </button>
        </div>
      </div>

      {/* CLI Prompt Search Input */}
      <div className="mb-6">
        <form onSubmit={onSearchSubmit} className="flex items-center gap-2 bg-black/80 border border-emerald-500/40 rounded px-3 py-2 text-xs">
          <span className="text-emerald-400 font-bold select-none">&gt;&gt; SCAN_QUERY:</span>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Type ticker symbol, category, or retailer domain..."
            className="flex-1 bg-transparent text-emerald-300 placeholder-zinc-600 focus:outline-none font-mono"
          />
          <button
            type="submit"
            className="px-3 py-1 bg-emerald-500 text-black font-black rounded hover:bg-emerald-400 transition-colors uppercase tracking-wider text-[11px]"
          >
            [EXECUTE]
          </button>
        </form>
      </div>

      {/* Monospaced Filter Chips */}
      <div className="flex items-center gap-2 overflow-x-auto pb-3 mb-4 text-xs no-scrollbar">
        {categories.map((cat) => {
          const isSelected = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-1 rounded text-xs uppercase tracking-wider transition-colors ${
                isSelected
                  ? "bg-emerald-500 text-black font-black"
                  : "bg-zinc-950 text-zinc-400 border border-zinc-800 hover:border-emerald-500/40 hover:text-emerald-400"
              }`}
            >
              [{cat}]
            </button>
          );
        })}
      </div>

      {/* High-Density Tabular Financial Matrix */}
      <div className="overflow-x-auto rounded border border-zinc-800/80 bg-black/60">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="bg-zinc-950 text-zinc-400 uppercase tracking-widest text-[10px] border-b border-zinc-800">
              <th className="py-2.5 px-3">TICKER / ID</th>
              <th className="py-2.5 px-3">ASSET SPECIFICATION</th>
              <th className="py-2.5 px-3">RETAILER</th>
              <th className="py-2.5 px-3 text-right">BID (OFFER)</th>
              <th className="py-2.5 px-3 text-right">ASK (HIGH)</th>
              <th className="py-2.5 px-3 text-center">30D VOLATILITY</th>
              <th className="py-2.5 px-3 text-right">ARBITRAGE SPREAD</th>
              <th className="py-2.5 px-3 text-center">ACTION</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-900 font-mono">
            {isLoading ? (
              [...Array(6)].map((_, i) => (
                <tr key={i} className="animate-pulse bg-zinc-950/40">
                  <td colSpan={8} className="py-4 px-3 text-zinc-600 text-center">
                    [PARSING INCOMING DATA PACKETS...]
                  </td>
                </tr>
              ))
            ) : products.length > 0 ? (
              products.map((prod, idx) => {
                const ticker = (prod.brand || prod.category || "PRD").slice(0, 4).toUpperCase() + "-" + prod.id;
                const originalPrice = prod.original_price_converted || prod.original_price;
                const discount = prod.discount_percent || 0;
                const sparkPath = generateSparkline(prod.id, discount);
                const isSelected = activeRow === prod.id;

                return (
                  <tr
                    key={prod.id}
                    onClick={() => setActiveRow(prod.id)}
                    className={`hover:bg-emerald-950/20 transition-colors cursor-pointer ${
                      isSelected ? "bg-emerald-950/30 border-l-2 border-emerald-400" : ""
                    }`}
                  >
                    <td className="py-3 px-3 text-emerald-400 font-bold whitespace-nowrap">
                      {ticker}
                    </td>
                    <td className="py-3 px-3">
                      <Link
                        href={`/products/${prod.canonical_slug || prod.id}`}
                        className="text-white hover:text-emerald-400 font-medium line-clamp-1 max-w-xs transition-colors"
                      >
                        {prod.title}
                      </Link>
                      <span className="text-[10px] text-zinc-500 uppercase">{prod.category}</span>
                    </td>
                    <td className="py-3 px-3 text-zinc-400 whitespace-nowrap">
                      {prod.brand || "Retailer Direct"}
                    </td>
                    <td className="py-3 px-3 text-right font-black text-white whitespace-nowrap">
                      {currencySymbol}{prod.best_price ? prod.best_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "N/A"}
                    </td>
                    <td className="py-3 px-3 text-right text-zinc-500 line-through whitespace-nowrap">
                      {originalPrice ? `${currencySymbol}${originalPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—"}
                    </td>
                    <td className="py-3 px-3 text-center">
                      <div className="inline-block w-28 h-6">
                        <svg viewBox="0 0 120 28" className="w-full h-full overflow-visible">
                          <path
                            d={sparkPath}
                            fill="none"
                            stroke={discount > 15 ? "#10b981" : "#eab308"}
                            strokeWidth="1.8"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right whitespace-nowrap">
                      {discount > 0 ? (
                        <span className="px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-500/40 text-[11px] font-bold">
                          ▼ -{Math.round(discount)}%
                        </span>
                      ) : (
                        <span className="text-zinc-600 text-[11px]">PARITY</span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-center whitespace-nowrap">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onQuickView(prod.id);
                        }}
                        className="px-2.5 py-1 bg-zinc-900 hover:bg-emerald-500 hover:text-black text-emerald-400 border border-emerald-500/40 rounded text-[10px] font-bold transition-all"
                      >
                        INSPECT
                      </button>
                    </td>
                  </tr>
                );
              })
            ) : (
              <tr>
                <td colSpan={8} className="py-8 text-center text-zinc-500">
                  NO TICKERS MATCHING SPECIFIED CRITERIA.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Terminal Footer Telemetry */}
      <div className="flex flex-wrap items-center justify-between gap-4 pt-4 mt-3 border-t border-zinc-900 text-[11px] text-zinc-500">
        <div className="flex items-center gap-3">
          <span>STATUS: ALL_ENGINES_NOMINAL</span>
          <span>•</span>
          <span>STORES: 850 CATALOGS</span>
        </div>
        <div className="flex items-center gap-2 text-zinc-400">
          <span>SHORTCUTS:</span>
          <kbd className="px-1.5 py-0.5 bg-zinc-900 border border-zinc-800 rounded text-emerald-400">ENTER</kbd> SEARCH
          <kbd className="px-1.5 py-0.5 bg-zinc-900 border border-zinc-800 rounded text-emerald-400">ESC</kbd> RESET
        </div>
      </div>
    </div>
  );
}
