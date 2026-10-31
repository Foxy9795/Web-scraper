"use client";

import React, { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { PriceHistoryPoint, StockEventPoint } from "@/lib/api";
import { PriceChart } from "@/components/PriceChart";
import { Sparkles, RefreshCw, Check } from "lucide-react";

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

/**
 * The re-scrape button. While stores are being re-read the arrows turn in steady half-turns with a soft ring pulsing behind them; the label slides to
 * its new words; when the job finishes the button shows a check for a moment, then settles back.
 */
function RescrapeButton({ running, canStop, accentText, accentBorder, onClick }: { running: boolean; canStop: boolean; accentText: string; accentBorder: string; onClick: () => void }) {
  const [done, setDone] = useState(false);
  const was = useRef(false);
  useEffect(() => {
    let timer: number | undefined;
    if (was.current && !running) {
      setDone(true);
      timer = window.setTimeout(() => setDone(false), 1800);
    }
    was.current = running;
    return () => window.clearTimeout(timer);
  }, [running]);
  const label = running ? (canStop ? "Stop re-reading" : "Re-reading stores...") : done ? "Prices updated" : "Re-scrape Now";
  return (
    <motion.button
      type="button"
      aria-label="Trigger live multi-tier re-scrape across all stores"
      onClick={onClick}
      disabled={running && !canStop}
      whileHover={{ scale: 1.04 }}
      whileTap={{ scale: 0.94 }}
      layout
      transition={{ type: "spring", stiffness: 420, damping: 30 }}
      className={`apple-button relative overflow-hidden bg-[var(--pill-bg)] backdrop-blur px-3.5 py-1.5 rounded-full text-xs font-bold ${accentText} border ${accentBorder} hover:border-[var(--border-hover)] hover:shadow-md transition-shadow flex items-center gap-1.5`}
    >
      {running && <motion.span aria-hidden="true" className="pointer-events-none absolute inset-0 rounded-full bg-current" initial={{ opacity: 0.12, scale: 0.6 }} animate={{ opacity: 0, scale: 1.5 }} transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }} />}
      <span className="relative inline-flex h-3.5 w-3.5 items-center justify-center">
        <AnimatePresence mode="wait" initial={false}>
          {done ? (
            <motion.span key="done" initial={{ scale: 0, rotate: -40 }} animate={{ scale: 1, rotate: 0 }} exit={{ scale: 0 }} transition={{ type: "spring", stiffness: 500, damping: 18 }}>
              <Check className="h-3.5 w-3.5" />
            </motion.span>
          ) : (
            <motion.span key="spin" animate={running ? { rotate: [0, 180, 360] } : { rotate: 0 }} transition={running ? { duration: 1.1, repeat: Infinity, ease: [0.65, 0, 0.35, 1] } : { type: "spring", stiffness: 260, damping: 20 }}>
              <RefreshCw className="h-3.5 w-3.5" />
            </motion.span>
          )}
        </AnimatePresence>
      </span>
      <span className="relative inline-flex overflow-hidden">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.span key={label} initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -14, opacity: 0 }} transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}>
            {label}
          </motion.span>
        </AnimatePresence>
      </span>
    </motion.button>
  );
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
    <div className="apple-glass rounded-3xl p-6 sm:p-8 mb-6 border border-white/10 shadow-2xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <span>Price history</span>
            <span
              className={`text-[11px] font-mono ${themeConfig.accentText} ${themeConfig.accentBg} px-2 py-0.5 rounded-full border ${themeConfig.accentBorder}`}
            >
              Read from the store
            </span>
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Every point is a price a store showed when it was checked.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <RescrapeButton running={isRescraping} canStop={!!onCancel} accentText={themeConfig.accentText} accentBorder={themeConfig.accentBorder} onClick={isRescraping && onCancel ? onCancel : onRescrape} />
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
