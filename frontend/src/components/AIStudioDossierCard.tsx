"use client";

import React from "react";
import { Sparkles, ShieldCheck, AlertTriangle, CheckCircle2, TrendingDown, Target, Bot } from "lucide-react";
import { AIDossierData } from "@/lib/api";

interface AIStudioDossierCardProps {
  data?: AIDossierData;
  currencySymbol?: string;
}

export const AIStudioDossierCard: React.FC<AIStudioDossierCardProps> = ({
  data,
  currencySymbol = "$",
}) => {
  if (!data) {
    return (
      <div className="p-8 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/10 rounded-2xl">
        AI Studio deal telemetry is being generated...
      </div>
    );
  }

  const recColor =
    data.recommendation === "BUY NOW"
      ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
      : data.recommendation === "WAIT"
      ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
      : data.recommendation === "DON'T BUY"
      ? "bg-rose-500/20 text-rose-300 border-rose-500/40"
      : "bg-blue-500/20 text-blue-300 border-blue-500/40";

  return (
    <div className="space-y-6">
      {/* Top Banner / Verdict Header */}
      <div className="apple-glass rounded-2xl p-6 border border-white/10 relative overflow-hidden">
        <div className="absolute top-0 right-0 p-4 opacity-10 pointer-events-none">
          <Bot className="w-32 h-32 text-indigo-400" />
        </div>

        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                <Sparkles className="w-3 h-3 text-indigo-300 animate-pulse" />
                Google AI Studio Intelligence
              </span>
              <span className="text-[10px] font-mono text-zinc-400 px-2 py-0.5 rounded bg-zinc-800/80 border border-zinc-700/60">
                Model: {data.model_used}
              </span>
            </div>
            <h3 className="text-xl font-bold text-white tracking-tight">Autonomous Purchase Recommendation</h3>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <span className="text-[10px] uppercase font-mono tracking-wider text-zinc-400 block">AI Confidence</span>
              <span className="text-lg font-bold font-mono text-white">{data.confidence_score}%</span>
            </div>
            <div className={`px-4 py-2 rounded-xl text-sm font-black tracking-wide border shadow-lg ${recColor}`}>
              {data.recommendation}
            </div>
          </div>
        </div>

        {/* Neural Verdict */}
        <div className="mt-5 p-4 rounded-xl bg-black/40 border border-white/5 relative z-10">
          <p className="text-sm text-zinc-200 leading-relaxed font-sans">{data.verdict}</p>
        </div>

        {/* Fake Discount Warning */}
        {data.is_fake_discount && (
          <div className="mt-4 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-rose-300">Artificial Markup Detected</h4>
              <p className="text-xs text-rose-200/80 mt-1 leading-relaxed">
                {data.fake_discount_explanation ||
                  "The advertised list price appears to have been inflated above historical levels to simulate a larger discount."}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Grid of Key Insights and Optimal Target */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Key Takeaways (Span 2 cols) */}
        <div className="md:col-span-2 apple-glass rounded-2xl p-5 border border-white/10">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <h4 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Neural Deal Highlights</h4>
          </div>
          <div className="space-y-2.5">
            {data.key_takeaways.map((point, idx) => (
              <div key={idx} className="flex items-start gap-2.5 text-xs text-zinc-300">
                <CheckCircle2 className="w-4 h-4 text-emerald-400/80 shrink-0 mt-0.5" />
                <span className="leading-snug">{point}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Optimal Target Price Card */}
        <div className="apple-glass rounded-2xl p-5 border border-white/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-3">
              <Target className="w-4 h-4 text-indigo-400" />
              <h4 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Target Buy Price</h4>
            </div>
            {data.optimal_target_price ? (
              <div>
                <div className="text-2xl font-black font-mono text-white mt-1">
                  {currencySymbol}{data.optimal_target_price.toFixed(2)}
                </div>
                <p className="text-[11px] text-zinc-400 mt-2 leading-snug">
                  Optimal buy threshold calculated by Google AI Studio based on 90-day pricing trajectory.
                </p>
              </div>
            ) : (
              <div>
                <div className="text-sm font-bold text-zinc-300 mt-1">Current Price Optimal</div>
                <p className="text-[11px] text-zinc-400 mt-2 leading-snug">
                  Current price is near historical lows; no immediate drop anticipated.
                </p>
              </div>
            )}
          </div>

          <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between text-[11px] font-mono text-zinc-400">
            <span>Decision Engine</span>
            <span className="text-emerald-400">Online & Verified</span>
          </div>
        </div>
      </div>
    </div>
  );
};
