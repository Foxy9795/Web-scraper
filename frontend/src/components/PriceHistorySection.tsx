"use client";

import React from "react";
import { PriceHistoryPoint } from "@/lib/api";
import { PriceChart } from "@/components/PriceChart";
import { Sparkles, RefreshCw } from "lucide-react";

interface PriceHistorySectionProps {
  priceHistory: PriceHistoryPoint[];
  currencySymbol: string;
  themeConfig: any;
  isRescraping: boolean;
  rescrapeFeedback: string | null;
  onRescrape: () => void;
}

export function PriceHistorySection({
  priceHistory,
  currencySymbol,
  themeConfig,
  isRescraping,
  rescrapeFeedback,
  onRescrape,
}: PriceHistorySectionProps) {
  return (
    <div className="apple-glass rounded-3xl p-6 sm:p-8 mb-10 border border-white/10 shadow-2xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <span>90-Day Authentic Price Telemetry</span>
            <span
              className={`text-[10px] font-mono ${themeConfig.accentText} ${themeConfig.accentBg} px-2 py-0.5 rounded-full border ${themeConfig.accentBorder}`}
            >
              Live Scrapes Only
            </span>
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Data points reflect exact prices captured during live scraping cascades.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Trigger live multi-tier re-scrape across all stores"
            disabled={isRescraping}
            onClick={onRescrape}
            className={`apple-button apple-glass-pill px-3.5 py-1.5 rounded-full text-xs font-bold ${themeConfig.accentText} hover:text-white border ${themeConfig.accentBorder} transition-all flex items-center gap-1.5`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRescraping ? "animate-spin" : ""}`} />
            <span>{isRescraping ? "Scraping Live..." : "Re-scrape Now"}</span>
          </button>
        </div>
      </div>

      {rescrapeFeedback && (
        <div
          className={`apple-glass rounded-2xl p-2.5 px-4 mb-4 text-xs font-medium border ${themeConfig.accentBorder} ${themeConfig.accentText} flex items-center gap-2 animate-fadeIn`}
        >
          <Sparkles className="w-3.5 h-3.5 flex-shrink-0" />
          <span>{rescrapeFeedback}</span>
        </div>
      )}

      <PriceChart
        history={priceHistory}
        currencySymbol={currencySymbol}
      />
    </div>
  );
}
