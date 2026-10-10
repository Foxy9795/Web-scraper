"use client";

import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Sparkles,
  ShieldAlert,
  Zap,
  Globe,
  Cpu,
  TrendingDown,
  Activity,
  Percent,
  Star,
} from "lucide-react";
import { IntelligenceSuiteData, fetchProductIntelligence, askGeminiForDossier } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { GhostPriceRadar } from "./GhostPriceRadar";
import { PriceMatchDossierModal } from "./PriceMatchDossierModal";
import { GeoArbitrageRadar } from "./GeoArbitrageRadar";
import { SpecIntelligenceRadar } from "./SpecIntelligenceRadar";
import { DepreciationTCOChart } from "./DepreciationTCOChart";
import DiscountAuthenticityRadar from "./DiscountAuthenticityRadar";
import QualityDriftRadar from "./QualityDriftRadar";
import { AIStudioDossierCard } from "./AIStudioDossierCard";
import { PriceMovementCard } from "./PriceMovementCard";

interface IntelligenceSuiteProps {
  productId: number;
}

type TabType = "ai_dossier" | "movement" | "ghost" | "discount_auth" | "price_match" | "quality_drift" | "geo" | "spec" | "depreciation";

export const IntelligenceSuite: React.FC<IntelligenceSuiteProps> = ({ productId }) => {
  const { themeConfig, playClickSound } = useSettings();
  const { currency, currencySymbol: requestedSymbol } = useCurrency();

  const [activeTab, setActiveTab] = useState<TabType>("ai_dossier");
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
      id: "ai_dossier" as TabType,
      label: "Deal check",
      icon: Sparkles,
      badge: data?.ai_dossier?.recommendation || "Deal check",
      badgeColor:
        data?.ai_dossier?.recommendation === "BUY NOW"
          ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30"
          : "bg-indigo-500/20 text-indigo-300 border-indigo-500/30",
    },
    {
      id: "movement" as TabType,
      label: "Price movement",
      icon: TrendingDown,
      badge: data?.price_movement?.trend === "FLASH_DROP" || data?.price_movement?.trend === "RAPID_DROP" ? "Falling" : data?.price_movement?.trend === "RISING" ? "Rising" : undefined,
      badgeColor: data?.price_movement?.trend === "RISING" ? "bg-rose-500/20 text-rose-300 border-rose-500/30" : "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
    },
    {
      id: "ghost" as TabType,
      label: "Ghost Pricing",
      icon: ShieldAlert,
      badge: data?.ghost_pricing.has_discrimination ? `${data.ghost_pricing.max_savings_pct}% Var` : undefined,
      badgeColor: "bg-rose-500/20 text-rose-300 border-rose-500/30",
    },
    {
      id: "discount_auth" as TabType,
      label: "Fake Discount Radar",
      icon: Percent,
      badge: data?.discount_authenticity?.is_fake_discount ? "Fake Sale" : undefined,
      badgeColor: "bg-rose-500/20 text-rose-300 border-rose-500/30",
    },
    {
      id: "price_match" as TabType,
      label: "Price Match",
      icon: Zap,
      badge: data?.price_match.is_eligible ? `+${currencySymbol}${data.price_match.best_savings_amount.toFixed(0)}` : undefined,
      badgeColor: "bg-amber-500/20 text-amber-300 border-amber-500/30",
    },
    {
      id: "quality_drift" as TabType,
      label: "Quality Drift",
      icon: Star,
      badge: data?.sentiment_drift?.warning_flag ? "Quality Warning" : undefined,
      badgeColor: "bg-rose-500/20 text-rose-300 border-rose-500/30",
    },
    {
      id: "geo" as TabType,
      label: "Global Arbitrage",
      icon: Globe,
      badge: data?.geo_arbitrage.has_arbitrage ? `Save ${currencySymbol}${data.geo_arbitrage.max_global_savings.toFixed(0)}` : undefined,
      badgeColor: "bg-zinc-800/80 text-zinc-200 border-zinc-700",
    },
    {
      id: "spec" as TabType,
      label: "Spec & Metric Cost",
      icon: Cpu,
      badge: data ? `${data.spec_intelligence.spec_integrity_score}% Full` : undefined,
      badgeColor: "bg-purple-500/20 text-purple-300 border-purple-500/30",
    },
    {
      id: "depreciation" as TabType,
      label: "TCO & Resale Curve",
      icon: TrendingDown,
      badge: data ? `Mo ${data.depreciation.optimal_exit_month}` : undefined,
      badgeColor: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
    },
  ];

  return (
    <section className="mt-12">
      {/* Section Header */}
      <div className="flex items-center justify-between gap-4 mb-5">
        <div className="flex items-center gap-2.5">
          <div className={`p-2 rounded-xl ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-lg sm:text-xl font-black text-white tracking-tight flex items-center gap-2">
              <span>PriceHound Intelligence Suite</span>
              <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-gradient-to-r from-cyan-500/20 to-blue-500/20 text-cyan-300 border border-cyan-400/40">
                PRO ACTIVE
              </span>
            </h3>
            <p className="text-xs text-zinc-400">
              Forensic anti-profiling radar, fake discount detection, review quality drift, price matching dossiers & TCO models.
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
        <div className="flex flex-wrap items-center gap-2 p-1.5 rounded-2xl bg-black/40 border border-white/10 mb-6 backdrop-blur-md">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                aria-label={`Switch to ${tab.label} tab`}
                onClick={() => {
                  playClickSound();
                  setActiveTab(tab.id);
                }}
                className={`apple-button relative flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold transition-all duration-200 ${
                  isActive
                    ? "bg-white/15 text-white shadow-md border border-white/20"
                    : "text-zinc-400 hover:text-zinc-200 hover:bg-white/5"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? themeConfig.accentText : "text-zinc-400"}`} />
                <span>{tab.label}</span>
                {tab.badge && (
                  <span className={`text-[9px] font-mono font-bold px-1.5 py-0.2 rounded-full border ${tab.badgeColor}`}>
                    {tab.badge}
                  </span>
                )}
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
          <div className="h-64 flex flex-col items-center justify-center gap-3 text-zinc-400 text-xs font-mono">
            <Activity className="w-6 h-6 animate-spin text-emerald-400" />
            <span>Computing forensic multi-persona and international intelligence...</span>
          </div>
        ) : error || !data ? (
          <div className="p-8 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/10 rounded-2xl">
            {error || "Unable to load intelligence data at this time."}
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
              {activeTab === "ai_dossier" && (
                <AIStudioDossierCard
                  data={data.ai_dossier}
                  currencySymbol={currencySymbol}
                  onAskGemini={async () => {
                    const dossier = await askGeminiForDossier(productId, currency);
                    setData((prev) => (prev ? { ...prev, ai_dossier: dossier } : prev));
                  }}
                />
              )}
              {activeTab === "movement" && <PriceMovementCard data={data.price_movement} currencySymbol={currencySymbol} />}
              {activeTab === "ghost" && (
                <GhostPriceRadar data={data.ghost_pricing} currencySymbol={currencySymbol} />
              )}
              {activeTab === "discount_auth" && (
                <DiscountAuthenticityRadar data={data.discount_authenticity} />
              )}
              {activeTab === "price_match" && (
                <PriceMatchDossierModal data={data.price_match} currencySymbol={currencySymbol} />
              )}
              {activeTab === "quality_drift" && (
                <QualityDriftRadar data={data.sentiment_drift} />
              )}
              {activeTab === "geo" && (
                <GeoArbitrageRadar data={data.geo_arbitrage} currencySymbol={currencySymbol} />
              )}
              {activeTab === "spec" && (
                <SpecIntelligenceRadar data={data.spec_intelligence} currencySymbol={currencySymbol} />
              )}
              {activeTab === "depreciation" && (
                <DepreciationTCOChart data={data.depreciation} currencySymbol={currencySymbol} />
              )}
            </motion.div>
          </AnimatePresence>
        )}
      </div>
    </section>
  );
};
