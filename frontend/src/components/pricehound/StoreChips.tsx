"use client";

import React from "react";
import { StoreMark } from "./atoms";
import { useCurrency } from "@/context/CurrencyContext";
import { ExternalLink } from "lucide-react";

export interface StoreOption {
  store: string;
  name: string;
  price: number;
  url?: string;
  inStock?: boolean;
}

interface StoreChipsProps {
  stores: StoreOption[];
  className?: string;
}

export const StoreChips: React.FC<StoreChipsProps> = ({ stores, className = "" }) => {
  const { formatPrice } = useCurrency();
  const lowestPrice = Math.min(...stores.map((s) => s.price));

  return (
    <div className={`space-y-2 ${className}`}>
      <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">
        Live store spread
      </span>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {stores.map((s) => {
          const isBest = s.price === lowestPrice;
          return (
            <a
              key={s.store}
              href={s.url || "#"}
              target="_blank"
              rel="noopener noreferrer"
              className={`group flex items-center justify-between rounded-xl border p-2.5 transition-all ${
                isBest
                  ? "border-emerald-500/40 bg-emerald-500/[0.08] shadow-[0_4px_16px_-4px_rgba(16,185,129,0.25)] hover:border-emerald-400"
                  : "border-white/[0.08] bg-white/[0.02] hover:border-white/20 hover:bg-white/[0.05]"
              }`}
            >
              <div className="flex items-center gap-2 min-w-0">
                <StoreMark id={s.store} size={20} />
                <span className="truncate text-xs font-semibold text-white">
                  {s.name}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span
                  className={`text-xs font-bold tabular-nums ${
                    isBest ? "text-emerald-300 font-extrabold" : "text-slate-300"
                  }`}
                >
                  {formatPrice(s.price)}
                </span>
                <ExternalLink className="h-3 w-3 text-slate-500 opacity-0 transition-opacity group-hover:opacity-100" />
              </div>
            </a>
          );
        })}
      </div>
    </div>
  );
};
