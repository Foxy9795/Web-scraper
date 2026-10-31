"use client";

import React from "react";
import { useCurrency } from "@/context/CurrencyContext";

interface DiscountAuthenticityRadarProps {
  data?: {
    current_price?: number;
    advertised_original_price?: number | null;
    advertised_discount_pct?: number;
    historical_avg_price?: number;
    historical_min_price?: number;
    historical_max_price?: number;
    authentic_discount_vs_avg?: number;
    data_points_analyzed?: number;
    enough_history?: boolean;
    history_summary?: { label?: string | null };
  };
}

/** The price figures only: what the store lists as the old price and what the recorded readings show. No verdict is drawn from them. */
export default function DiscountAuthenticityRadar({ data }: DiscountAuthenticityRadarProps) {
  const { currencySymbol } = useCurrency();
  const formatPrice = (val: number) => `${currencySymbol}${val.toFixed(2)}`;

  if (!data) {
    return <div className="p-6 text-center text-zinc-400 text-xs">List-price figures are not available for this item.</div>;
  }

  const vsAvg = data.authentic_discount_vs_avg;
  const tiles = [
    {
      label: "List price the store shows",
      value: data.advertised_original_price ? formatPrice(data.advertised_original_price) : "None listed",
      note: data.advertised_discount_pct ? `-${data.advertised_discount_pct}% marked by the store` : "No old price shown",
    },
    {
      label: "Highest price read",
      value: data.historical_max_price ? formatPrice(data.historical_max_price) : "Not enough readings",
      note: "Highest in the recorded readings",
    },
    {
      label: "Average price read",
      value: data.historical_avg_price ? formatPrice(data.historical_avg_price) : "Not enough readings",
      note: "Average of the recorded readings",
    },
    {
      label: "Now compared with the average",
      value: vsAvg === undefined || vsAvg === null || !data.historical_avg_price ? "Not enough readings" : vsAvg > 0 ? `${vsAvg}% below` : vsAvg < 0 ? `${Math.abs(vsAvg)}% above` : "Equal",
      note: "Price now against that average",
    },
  ];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {tiles.map((t) => (
          <div key={t.label} className="rounded-2xl border border-white/10 bg-white/[0.02] p-3.5">
            <span className="mb-1 block text-[11px] font-semibold text-zinc-400">{t.label}</span>
            <div className="text-sm font-bold text-white">{t.value}</div>
            <span className="text-[11px] text-zinc-400">{t.note}</span>
          </div>
        ))}
      </div>
      <p className="text-[11px] font-mono text-zinc-400">{data.history_summary?.label ?? `${data.data_points_analyzed ?? 0} recorded readings`}. These are figures, not a verdict.</p>
    </div>
  );
}
