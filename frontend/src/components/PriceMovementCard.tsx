"use client";

import React from "react";
import { TrendingDown, TrendingUp, Layers } from "lucide-react";
import { PriceMovement } from "@/lib/api";

/** Every figure is shown only when the recorded history supports it; otherwise the card says what is missing. */
export const PriceMovementCard: React.FC<{ data?: PriceMovement; currencySymbol?: string; historyLabel?: string | null }> = ({ data, currencySymbol = "$", historyLabel }) => {
  if (!data) {
    return <div className="p-8 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/10 rounded-2xl">Price movement is not available yet.</div>;
  }
  const change = data.change_24h;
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
      icon: Layers,
      label: "How much it moves",
      value: data.volatility !== null ? `${(data.volatility * 100).toFixed(1)}%` : "Not enough history",
      note: data.volatility !== null ? "Typical swing around its average price" : data.reasons.volatility,
      tone: data.volatility !== null ? "text-zinc-100" : "text-zinc-400",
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
