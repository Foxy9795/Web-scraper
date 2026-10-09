"use client";

import React from "react";
import { Star, AlertTriangle, CheckCircle, TrendingUp, TrendingDown, Activity } from "lucide-react";

interface QualityDriftRadarProps {
  data?: {
    product_title?: string;
    overall_rating?: number | null;
    review_count?: number;
    recent_30d_rating?: number | null;
    rating_delta?: number;
    drift_status?: string;
    drift_label?: string;
    badge_color?: string;
    warning_flag?: boolean;
    recent_reviews_count?: number;
    summary?: string;
  };
}

export default function QualityDriftRadar({ data }: QualityDriftRadarProps) {
  if (!data) {
    return (
      <div className="p-6 text-center text-zinc-400 text-xs">
        Review quality drift telemetry unavailable.
      </div>
    );
  }

  const isWarning = data.warning_flag;
  const delta = data.rating_delta || 0;

  return (
    <div className="space-y-6">
      {/* Top Banner / Verdict */}
      <div className={`p-4 rounded-2xl border ${isWarning ? 'border-rose-500/30 bg-rose-500/10 text-rose-300' : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'} flex items-start gap-3`}>
        {isWarning ? (
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
        ) : (
          <CheckCircle className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
        )}
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="font-bold text-sm text-white">{data.drift_label}</span>
            <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase ${isWarning ? 'bg-rose-500/30 text-rose-300' : 'bg-emerald-500/30 text-emerald-300'}`}>
              {delta > 0 ? `+${delta.toFixed(1)}★ Trend` : `${delta.toFixed(1)}★ Trend`}
            </span>
          </div>
          <p className="text-xs text-zinc-200 leading-relaxed">
            {data.summary}
          </p>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">Lifetime Rating</span>
          <div className="text-sm font-bold text-white flex items-center gap-1">
            <span>{data.overall_rating != null ? data.overall_rating.toFixed(1) : "—"}</span>
            <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
          </div>
          <span className="text-[10px] text-zinc-400">{data.review_count ? `${data.review_count} reviews` : "no review data"}</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">Recent 60-Day Score</span>
          <div className="text-sm font-bold text-white flex items-center gap-1">
            <span>{data.recent_30d_rating != null ? data.recent_30d_rating.toFixed(1) : "—"}</span>
            <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
          </div>
          <span className="text-[10px] text-zinc-400">Recent Batch Velocity</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">Sentiment Drift Delta</span>
          <div className={`text-sm font-bold flex items-center gap-1 ${delta < 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
            {delta < 0 ? <TrendingDown className="w-3.5 h-3.5" /> : <TrendingUp className="w-3.5 h-3.5" />}
            <span>{delta > 0 ? `+${delta.toFixed(1)}★` : `${delta.toFixed(1)}★`}</span>
          </div>
          <span className="text-[10px] text-zinc-400">Deviation from Baseline</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-zinc-950/60 border border-zinc-800">
          <span className="text-[10px] text-zinc-400 font-semibold block mb-1">Hardware / Revision Risk</span>
          <div className={`text-sm font-bold ${isWarning ? 'text-rose-400' : 'text-emerald-400'}`}>
            {isWarning ? 'HIGH RISK' : 'LOW RISK'}
          </div>
          <span className="text-[10px] text-zinc-400">Component Integrity</span>
        </div>
      </div>

      <div className="p-4 rounded-2xl bg-zinc-950/40 border border-zinc-800 text-xs text-zinc-400 leading-relaxed">
        💡 <strong>How Quality Drift Works</strong>: Manufacturers often silently update internal components (e.g. switching from TLC to QLC NAND in SSDs, or changing audio driver suppliers) without updating the product name. PriceHound monitors temporal rating drift to alert you to batch-level quality drops.
      </div>
    </div>
  );
}
