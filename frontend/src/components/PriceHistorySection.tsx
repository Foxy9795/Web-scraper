"use client";

import React from "react";
import { PriceHistoryPoint, StockEventPoint } from "@/lib/api";
import { PriceChart } from "@/components/PriceChart";
import { Sparkles, RefreshCw } from "lucide-react";

interface PriceHistorySectionProps {
  priceHistory: PriceHistoryPoint[];
  stockEvents?: StockEventPoint[];
  currencySymbol: string;
  themeConfig: any;
  isRescraping: boolean;
  jobPanel?: React.ReactNode;
  onRescrape: () => void;
  onCancel?: () => void;
  /** Stores that say the item is unavailable right now: their prices are not drawn. */
  unavailableStores?: string[];
}

export function PriceHistorySection({
  priceHistory,
  stockEvents,
  currencySymbol,
  themeConfig,
  isRescraping,
  jobPanel,
  onRescrape,
  onCancel,
  unavailableStores,
}: PriceHistorySectionProps) {
  return (
    <div className="apple-glass rounded-3xl p-6 sm:p-8 mb-10 border border-white/10 shadow-2xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <span>Price history</span>
            <span
              className={`text-[10px] font-mono ${themeConfig.accentText} ${themeConfig.accentBg} px-2 py-0.5 rounded-full border ${themeConfig.accentBorder}`}
            >
              Read from the store
            </span>
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Every point is a price a store showed when it was checked.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Trigger live multi-tier re-scrape across all stores"
            onClick={isRescraping && onCancel ? onCancel : onRescrape}
            disabled={isRescraping && !onCancel}
            className={`apple-button apple-glass-pill px-3.5 py-1.5 rounded-full text-xs font-bold ${themeConfig.accentText} hover:text-white border ${themeConfig.accentBorder} transition-all flex items-center gap-1.5`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRescraping ? "animate-spin" : ""}`} />
            <span>{isRescraping ? (onCancel ? "Stop re-reading" : "Re-reading stores...") : "Re-scrape Now"}</span>
          </button>
        </div>
      </div>

      {jobPanel}

      <PriceChart
        history={priceHistory}
        stockEvents={stockEvents}
        currencySymbol={currencySymbol}
        unavailableStores={unavailableStores}
      />
    </div>
  );
}
