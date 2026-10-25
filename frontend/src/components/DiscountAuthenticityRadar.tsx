"use client";

import React from "react";
import { ShieldAlert, ShieldCheck, Tag, Sparkles, AlertTriangle, Layers, Percent } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";

interface DiscountAuthenticityRadarProps {
  data?: {
    current_price?: number;
    advertised_original_price?: number | null;
    advertised_discount_pct?: number;
    is_fake_discount?: boolean;
    inflation_gap?: number;
    historical_avg_price?: number;
    historical_min_price?: number;
    historical_max_price?: number;
    authentic_discount_vs_avg?: number;
    verdict?: string;
    verdict_label?: string;
    badge_color?: string;
    explanation?: string;
    stacking_tips?: string[];
    data_points_analyzed?: number;
    history_summary?: { label?: string | null };
  };
}

export default function DiscountAuthenticityRadar({ data }: DiscountAuthenticityRadarProps) {
  const { currencySymbol } = useCurrency();
  const formatPrice = (val: number) => `${currencySymbol}${val.toFixed(2)}`;

  if (!data) {
    return (
      <div className="p-6 text-center text-zinc-400 text-xs">
        Discount authenticity data unavailable for this item.
      </div>
    );
  }

  const isFake = data.is_fake_discount;
  const verdictColor =
    data.verdict === "INSUFFICIENT_HISTORY"
      ? "text-zinc-300 border-zinc-500/30 bg-zinc-500/10"
      : isFake
      ? "text-rose-400 border-rose-500/30 bg-rose-500/10"
      : "text-emerald-400 border-emerald-500/30 bg-emerald-500/10";

  return (
    <div className="space-y-6">
      {/* Top Banner / Verdict */}
      <div className={`p-4 rounded-2xl border ${verdictColor} flex items-start gap-3`}>
        {isFake ? (
          <ShieldAlert className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
        ) : (
          <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
        )}
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="font-bold text-sm text-white">{data.verdict_label}</span>
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-950/80 font-bold uppercase tracking-wider">
              {data.history_summary?.label ?? `${data.data_points_analyzed ?? 0} recorded readings`}
            </span>
          </div>
          <p className="text-xs text-zinc-300 leading-relaxed">
            {data.explanation}
          </p>
        </div>
      </div>

      {/* Metric Breakdown Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">Advertised &quot;Was&quot; Price</span>
          <div className="text-sm font-bold text-zinc-200">
            {data.advertised_original_price ? formatPrice(data.advertised_original_price) : "None Listed"}
          </div>
          <span className="text-[10px] text-zinc-400">
            {data.advertised_discount_pct ? `-${data.advertised_discount_pct}% marked` : 'Standard'}
          </span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">90-Day Max Selling Price</span>
          <div className="text-sm font-bold text-zinc-200">
            {data.historical_max_price ? formatPrice(data.historical_max_price) : "N/A"}
          </div>
          <span className={`text-[10px] ${isFake ? 'text-rose-400 font-bold' : 'text-zinc-400'}`}>
            {isFake ? `+${formatPrice(data.inflation_gap || 0)} Inflated` : 'Highest recorded'}
          </span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">90-Day True Average</span>
          <div className="text-sm font-bold text-sky-400">
            {data.historical_avg_price ? formatPrice(data.historical_avg_price) : "N/A"}
          </div>
          <span className="text-[10px] text-zinc-400">Normal Baseline</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">True Savings vs Avg</span>
          <div className="text-sm font-bold text-emerald-400">
            {data.authentic_discount_vs_avg}% OFF
          </div>
          <span className="text-[10px] text-emerald-500 font-medium">Real Historical Depth</span>
        </div>
      </div>

      {/* Coupon Stacking & Policy Stacking Advisory */}
      {data.stacking_tips && data.stacking_tips.length > 0 && (
        <div className="p-4 rounded-2xl bg-zinc-950/40 border border-zinc-800 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <Layers className="w-4 h-4 text-sky-400" />
            <span>Coupon Stacking & Policy Stacking Advisory</span>
          </div>
          <ul className="space-y-1.5 text-xs text-zinc-300">
            {data.stacking_tips.map((tip, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="text-sky-400 font-bold">•</span>
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
