"use client";

import React from "react";
import { motion } from "framer-motion";
import { Cpu, CheckCircle2, AlertTriangle, Scale, Zap, HardDrive, Layers, Sparkles } from "lucide-react";
import { SpecIntelligenceData, UnitMetric } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

interface SpecIntelligenceRadarProps {
  data: SpecIntelligenceData;
  currencySymbol: string;
}

export const SpecIntelligenceRadar: React.FC<SpecIntelligenceRadarProps> = ({
  data,
  currencySymbol,
}) => {
  const { themeConfig } = useSettings();

  return (
    <div className="space-y-5">
      {/* Top Banner */}
      <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-purple-500/10 via-pink-500/5 to-transparent border border-purple-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className={`p-3 rounded-2xl ${data.is_spec_verified ? "bg-purple-500/20 text-purple-400 border border-purple-500/40" : "bg-amber-500/20 text-amber-400 border border-amber-500/40"}`}>
            <Cpu className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-purple-400">Spec & Shrinkflation Radar</span>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                data.is_spec_verified
                  ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                  : "bg-amber-500/20 text-amber-300 border border-amber-500/40"
              }`}>
                {data.spec_integrity_score}% SPEC INTEGRITY
              </span>
            </div>
            <h4 className="text-sm sm:text-base font-bold text-white mt-0.5">
              {data.verdict}
            </h4>
          </div>
        </div>

        <div className="flex flex-col items-end shrink-0 pl-2">
          <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-400">Shrinkflation Risk</span>
          <span className={`text-sm sm:text-base font-black font-mono ${
            data.shrinkflation_risk_level === "LOW_RISK" ? "text-emerald-400" :
            data.shrinkflation_risk_level === "MODERATE_RISK" ? "text-amber-400" : "text-rose-400"
          }`}>
            {data.shrinkflation_risk_level.replace("_", " ")}
          </span>
        </div>
      </div>

      {/* Unit Metric Cost Badges */}
      {data.unit_metrics.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
          {data.unit_metrics.map((m, idx) => (
            <div
              key={idx}
              className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider">{m.metric_name}</span>
                <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-300 border border-purple-500/30">
                  {m.benchmark_rating}
                </span>
              </div>
              <div>
                <div className="text-base sm:text-lg font-black text-white font-mono">
                  {m.value}
                </div>
                <span className="text-[10px] text-zinc-500 block mt-0.5">{m.spec_extracted}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Downgrade & Revision Warnings */}
      {data.downgrade_flags.length > 0 ? (
        <div className="p-4 rounded-xl bg-amber-950/20 border border-amber-500/30 space-y-2">
          <div className="flex items-center gap-2 text-amber-400 text-xs font-bold uppercase">
            <AlertTriangle className="w-4 h-4" />
            <span>Hardware Component Discrepancies</span>
          </div>
          <ul className="text-xs text-zinc-300 space-y-1 pl-5 list-disc">
            {data.downgrade_flags.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="p-4 rounded-xl bg-emerald-950/20 border border-emerald-500/20 flex items-center gap-3">
          <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
          <p className="text-xs text-zinc-300">
            No silent hardware revisions, component downgrades, or package shrinkflation detected for this product.
          </p>
        </div>
      )}
    </div>
  );
};
