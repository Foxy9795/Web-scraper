"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { ShieldAlert, ShieldCheck, Smartphone, Monitor, EyeOff, MapPin, Sparkles, Check, ArrowRight, ExternalLink } from "lucide-react";
import { GhostPricingData, GhostPricePersona } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

interface GhostPriceRadarProps {
  data: GhostPricingData;
  currencySymbol: string;
}

export const GhostPriceRadar: React.FC<GhostPriceRadarProps> = ({
  data,
  currencySymbol,
}) => {
  const { themeConfig, playClickSound } = useSettings();
  const [unlockedPersona, setUnlockedPersona] = useState<string | null>(null);

  const getPersonaIcon = (id: string) => {
    switch (id) {
      case "mobile_ios":
        return <Smartphone className="w-4 h-4 text-emerald-400" />;
      case "incognito_new":
        return <EyeOff className="w-4 h-4 text-purple-400" />;
      case "regional_tier":
        return <MapPin className="w-4 h-4 text-amber-400" />;
      default:
        return <Monitor className="w-4 h-4 text-zinc-300" />;
    }
  };

  return (
    <div className="space-y-5">
      {/* Overview Banner */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-4 sm:p-5 rounded-2xl bg-white/[0.03] border border-white/10">
        <div className="flex items-start gap-3.5">
          <div className={`p-2.5 rounded-xl ${data.has_discrimination ? "bg-rose-500/20 text-rose-400 border border-rose-500/30" : "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"}`}>
            {data.has_discrimination ? <ShieldAlert className="w-5 h-5" /> : <ShieldCheck className="w-5 h-5" />}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h4 className="text-sm sm:text-base font-bold text-white">
                {data.tested === false ? "Device comparison not run" : data.has_discrimination ? "Pricing difference found between devices" : "Same price on every tested device"}
              </h4>
              <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${
                data.tested === false ? "bg-zinc-500/20 text-zinc-300 border border-zinc-500/40" :
                data.discrimination_level === "HIGH" ? "bg-rose-500/20 text-rose-300 border border-rose-500/40" :
                data.discrimination_level === "MODERATE" ? "bg-amber-500/20 text-amber-300 border border-amber-500/40" :
                "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
              }`}>
                {data.tested === false ? "NOT TESTED" : `${data.discrimination_level} VARIANCE`}
              </span>
            </div>
            <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
              {data.actionable_tip}
            </p>
          </div>
        </div>

        {data.max_savings_amount > 0 && (
          <div className="flex flex-col items-end shrink-0 pl-2">
            <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-400">Persona Savings</span>
            <span className="text-lg sm:text-xl font-black text-emerald-400 font-mono">
              +{currencySymbol}{data.max_savings_amount.toFixed(2)} ({data.max_savings_pct}%)
            </span>
          </div>
        )}
      </div>

      {/* Personas Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 sm:gap-4">
        {data.personas.map((p) => {
          const isSelected = unlockedPersona === p.id || p.is_lowest;
          return (
            <motion.div
              key={p.id}
              whileHover={{ y: -2 }}
              className={`p-4 rounded-2xl border transition-all relative overflow-hidden ${
                p.is_lowest
                  ? "bg-emerald-950/20 border-emerald-500/40 shadow-lg shadow-emerald-950/30"
                  : "bg-white/[0.02] border-white/10 hover:border-white/20"
              }`}
            >
              {p.is_lowest && (
                <div className="absolute top-0 right-0 bg-gradient-to-l from-emerald-500 to-teal-500 text-black text-[9px] font-black uppercase tracking-wider px-3 py-0.5 rounded-bl-xl shadow-sm flex items-center gap-1">
                  <Sparkles className="w-2.5 h-2.5" />
                  Lowest Ghost Price
                </div>
              )}

              <div className="flex items-start justify-between gap-2 mb-2">
                <div className="flex items-center gap-2">
                  <div className="p-1.5 rounded-lg bg-black/40 border border-white/10">
                    {getPersonaIcon(p.id)}
                  </div>
                  <div>
                    <h5 className="text-xs font-bold text-white">{p.name}</h5>
                    <span className="text-[10px] text-zinc-400 font-mono">{p.browser}</span>
                  </div>
                </div>

                <div className="text-right">
                  <div className="text-sm sm:text-base font-black text-white font-mono">
                    {currencySymbol}{p.price.toFixed(2)}
                  </div>
                  {p.price_diff !== 0 && (
                    <span className={`text-[10px] font-mono font-semibold ${p.price_diff < 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {p.price_diff < 0 ? "" : "+"}{currencySymbol}{p.price_diff.toFixed(2)}
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-3 pt-3 border-t border-white/5 flex items-center justify-between gap-2">
                <span className="text-[11px] text-zinc-300">
                  {p.recommendation}
                </span>
                {p.is_lowest ? (
                  <span className="inline-flex items-center gap-1 text-[10px] font-bold text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/30">
                    <Check className="w-3 h-3" /> Active Baseline
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      playClickSound();
                      setUnlockedPersona(p.id);
                    }}
                    className="text-[10px] font-bold text-zinc-400 hover:text-white transition-colors flex items-center gap-1"
                  >
                    Simulate <ArrowRight className="w-2.5 h-2.5" />
                  </button>
                )}
              </div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
};
