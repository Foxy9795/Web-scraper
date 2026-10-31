"use client";

import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Sparkles,
  TrendingDown,
  Activity,
  Percent,
} from "lucide-react";
import { IntelligenceSuiteData, fetchProductIntelligence } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import DiscountAuthenticityRadar from "./DiscountAuthenticityRadar";
import { PriceMovementCard } from "./PriceMovementCard";

interface IntelligenceSuiteProps {
  productId: number;
}

type TabType = "movement" | "discount_auth";

export const IntelligenceSuite: React.FC<IntelligenceSuiteProps> = ({ productId }) => {
  const { themeConfig, playClickSound } = useSettings();
  const { currency, currencySymbol: requestedSymbol } = useCurrency();

  const [activeTab, setActiveTab] = useState<TabType>("movement");
  const [data, setData] = useState<IntelligenceSuiteData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // The figures come back in the requested currency, or - when none of the product's prices has an exchange rate to it - in the store's own
  // currency (`data.currency`, explained by `data.currency_note`). Label them with the currency they are really in.
  const currencySymbol = data?.currency && data.currency !== currency ? getCurrencySymbol(data.currency) : requestedSymbol;

  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);
    setError(null);

    fetchProductIntelligence(productId, currency)
      .then((res) => {
        if (isMounted) {
          setData(res);
          setIsLoading(false);
        }
      })
      .catch((err) => {
        if (isMounted) {
          setError(err.message || "Failed to load intelligence data");
          setIsLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [productId, currency]);

  const tabs = [
    {
      id: "movement" as TabType,
      label: "Price changes",
      icon: TrendingDown,
    },
    {
      id: "discount_auth" as TabType,
      label: "List price",
      icon: Percent,
    },
  ];

  return (
    <section aria-label="More checks on this product" className="mt-6">
      {/* Section Header */}
      <div className="flex items-center justify-between gap-4 mb-5">
        <div className="flex items-center gap-2.5">
          <div className={`p-2 rounded-xl ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg sm:text-xl font-black text-white tracking-tight">Price figures</h2>
            <p className="text-xs text-zinc-400">
              Figures from the recorded readings. They say when there is not enough data, and they do not give a verdict.
            </p>
          </div>
        </div>
      </div>

      {/* Main Glass Card Container */}
      <div className="apple-glass rounded-3xl p-5 sm:p-7 border border-white/15 shadow-2xl relative overflow-hidden">
        {/* Glow */}
        <div
          className="absolute top-0 right-1/4 w-96 h-96 rounded-full blur-3xl pointer-events-none opacity-20"
          style={{ background: themeConfig.glowColor }}
        />

        {/* Tab Navigation Pill Bar */}
        <div role="tablist" aria-label="Checks on this product" className="flex flex-wrap items-center gap-2 p-1.5 rounded-2xl bg-black/40 border border-white/10 mb-6 backdrop-blur-md">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => {
                  playClickSound();
                  setActiveTab(tab.id);
                }}
                className={`apple-button relative flex items-center gap-2 px-3.5 py-2.5 rounded-xl text-xs font-bold transition-all duration-200 ${
                  isActive
                    ? "bg-white/15 text-white shadow-md border border-white/20"
                    : "text-zinc-400 hover:text-zinc-200 hover:bg-white/5"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? themeConfig.accentText : "text-zinc-400"}`} aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {data?.currency_note && (
          <div className="mb-4 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-[11px] font-mono text-amber-200">
            {data.currency_note}
          </div>
        )}

        {/* Content Area */}
        {isLoading ? (
          <div role="status" className="h-64 flex flex-col items-center justify-center gap-3 text-zinc-400 text-sm">
            <Activity className="w-6 h-6 animate-spin text-[var(--accent-text)]" aria-hidden="true" />
            <span>Loading the checks...</span>
          </div>
        ) : error || !data ? (
          <div role="alert" className="p-8 text-center text-zinc-400 text-sm border border-dashed border-white/10 rounded-2xl">
            Could not load these checks{error ? `: ${error}` : "."}
          </div>
        ) : (
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.18 }}
            >
              {activeTab === "movement" && <PriceMovementCard data={data.price_movement} currencySymbol={currencySymbol} historyLabel={data.history_summary?.label} />}
              {activeTab === "discount_auth" && (
                <DiscountAuthenticityRadar data={data.discount_authenticity ? { ...data.discount_authenticity, history_summary: data.discount_authenticity.history_summary ?? data.history_summary } : undefined} />
              )}
            </motion.div>
          </AnimatePresence>
        )}
      </div>
    </section>
  );
};
