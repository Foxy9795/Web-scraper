"use client";

import React from "react";
import { TrendingDown, TrendingUp, Activity, ScanSearch, Layers } from "lucide-react";
import { PriceMovement } from "@/lib/api";

const TREND_COPY: Record<string, { label: string; tone: string }> = {
  FLASH_DROP: { label: "Sharp drop", tone: "text-emerald-400" },
  RAPID_DROP: { label: "Falling fast", tone: "text-emerald-400" },
  DECLINING: { label: "Slowly falling", tone: "text-emerald-400" },
  STABLE: { label: "Steady", tone: "text-zinc-300" },
  RISING: { label: "Rising", tone: "text-rose-400" },
};

/** Every figure is shown only when the recorded history supports it; otherwise the card says what is missing. */
export const PriceMovementCard: React.FC<{ data?: PriceMovement; currencySymbol?: string; historyLabel?: string | null }> = ({ data, currencySymbol = "$", historyLabel }) => {
  if (!data) {
    return <div className="p-8 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/10 rounded-2xl">Price movement is not available yet.</div>;
  }
  const change = data.change_24h;
  const trend = data.trend ? TREND_COPY[data.trend] : null;
  const money = (n: number | null) => (n === null ? "—" : `${currencySymbol}${n.toFixed(2)}`);

  const tiles = [
    {
      icon: change && change.percent > 0 ? TrendingUp : TrendingDown,
      label: "Last 24 hours",
      value: change ? `${change.percent > 0 ? "+" : ""}${change.percent.toFixed(1)}%` : "Not enough history",
      note: change ? `${money(change.from_price)} → now, over ${change.hours_between.toFixed(0)} h` : data.reasons.change_24h,
      tone: change ? (change.percent < 0 ? "text-emerald-400" : change.percent > 0 ? "text-rose-400" : "text-zinc-200") : "text-zinc-400",
    },
    {
      icon: Activity,
      label: "Trend",
      value: trend ? trend.label : "Not enough history",
      note: trend ? "From the 24-hour change" : data.reasons.change_24h,
      tone: trend ? trend.tone : "text-zinc-400",
    },
    {
      icon: Layers,
      label: "How much it moves",
      value: data.volatility !== null ? `${(data.volatility * 100).toFixed(1)}%` : "Not enough history",
      note: data.volatility !== null ? "Typical swing around its average price" : data.reasons.volatility,
      tone: data.volatility !== null ? "text-zinc-100" : "text-zinc-400",
    },
    {
      icon: ScanSearch,
      label: "Unusually low today?",
      value: data.unusually_low === null ? "Not enough history" : data.unusually_low ? "Yes, unusual" : data.lowest !== null && data.lowest === data.highest ? "No change seen" : "No",
      note: data.unusually_low === null ? data.reasons.unusually_low : data.unusually_low ? `${Math.abs(data.z_score ?? 0).toFixed(1)}× its usual spread below the average. Could be a deal or a pricing error: check the store.` : data.lowest !== null && data.lowest === data.highest ? "The price has not changed in the recorded readings, so there is no range to compare with" : "Within its normal range",
      tone: data.unusually_low ? "text-amber-400" : data.unusually_low === null ? "text-zinc-400" : "text-zinc-100",
    },
  ];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {tiles.map((t) => (
          <div key={t.label} className="rounded-2xl p-5 border border-white/10 bg-white/[0.02]">
            <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-wider text-zinc-400">
              <t.icon className="w-3.5 h-3.5" /> {t.label}
            </div>
            <div className={`mt-2 text-xl font-bold ${t.tone}`}>{t.value}</div>
            <p className="mt-1 text-xs text-zinc-400 leading-snug">{t.note}</p>
          </div>
        ))}
      </div>
      <p className="text-[11px] font-mono text-zinc-400">
        Based on {data.readings} verified reading{data.readings === 1 ? "" : "s"} over {data.span_days.toFixed(1)} day{data.span_days === 1 ? "" : "s"}
        {data.lowest !== null && data.highest !== null ? ` · lowest ${money(data.lowest)}, highest ${money(data.highest)}` : ""}.
        {historyLabel ? ` ${historyLabel}.` : ""}
      </p>
    </div>
  );
};
