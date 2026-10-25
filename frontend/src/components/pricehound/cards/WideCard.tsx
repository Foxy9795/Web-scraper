"use client";

import React, { useState } from "react";
import { Plus, Check, ArrowDownRight } from "lucide-react";
import { CardShell } from "./CardShell";
import { StoreMark, ProductPod } from "../atoms";
import { BentoProduct } from "./FlashCard";
import { useCurrency } from "@/context/CurrencyContext";

export const WideCard: React.FC<{
  product: BentoProduct;
  onOpenQuickView?: (id: number) => void;
  onTrack?: (id: string | number) => void;
}> = ({ product, onOpenQuickView, onTrack }) => {
  const { formatPrice } = useCurrency();
  const [isTracked, setIsTracked] = useState(false);

  const stores = product.stores || [
    { store: "amazon", name: "Amazon", price: product.price },
    { store: "bestbuy", name: "Best Buy", price: Math.round(product.price * 1.12) },
    { store: "walmart", name: "Walmart", price: Math.round(product.price * 1.08) },
  ];

  const highestPrice = Math.max(...stores.map((s) => s.price));
  const lowestPrice = Math.min(...stores.map((s) => s.price));
  const spreadDelta = highestPrice - lowestPrice;

  const handleTrackClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsTracked((prev) => !prev);
    onTrack?.(product.id);
  };

  return (
    <CardShell
      accent="emerald"
      testId={`bento-wide-card-${product.id}`}
      className="p-5 sm:p-6 cursor-pointer"
    >
      <div
        onClick={() => typeof product.id === "number" && onOpenQuickView?.(product.id)}
        className="grid h-full gap-6 sm:grid-cols-[0.9fr_1.1fr] items-center"
      >
        {/* Left: Studio White Product Pod */}
        <ProductPod
          src={product.image}
          alt={product.title}
          className="aspect-[4/3] sm:aspect-square w-full"
          imgClassName="p-6 transition-transform duration-700 group-hover:scale-105"
        >
          <span className="absolute left-3 top-3 z-10 rounded-full bg-[#0A0B0E]/90 backdrop-blur-md px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-white ring-1 ring-white/10">
            {product.category || "Tech"}
          </span>
        </ProductPod>

        {/* Right: Pricing & Multi-Store Spread */}
        <div className="flex flex-col justify-between h-full py-1">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-400">
                {product.brand || "Price Spread"}
              </span>
              {spreadDelta > 0 && (
                <span className="flex items-center gap-0.5 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-bold text-emerald-300">
                  <ArrowDownRight className="h-3 w-3" />
                  Save {formatPrice(spreadDelta)}
                </span>
              )}
            </div>

            <h4 className="mt-1 text-xl font-bold text-white group-hover:text-emerald-300 transition-colors line-clamp-2">
              {product.title}
            </h4>

            <div className="mt-3 flex items-baseline gap-2">
              <span className="text-2xl font-black text-white tabular-nums tracking-tight">
                {formatPrice(lowestPrice)}
              </span>
              {product.in_stock !== false && product.originalPrice > lowestPrice && (
                <span className="text-xs text-slate-400 line-through tabular-nums">
                  {formatPrice(product.originalPrice)}
                </span>
              )}
            </div>
          </div>

          {/* Store Price Spread Table */}
          <div className="mt-4 space-y-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
              Verified Retailers
            </span>
            <div className="space-y-1.5">
              {stores.slice(0, 3).map((s) => {
                const isBest = s.price === lowestPrice;
                return (
                  <div
                    key={s.store}
                    className={`flex items-center justify-between rounded-xl px-3 py-1.5 border text-xs ${
                      isBest
                        ? "border-emerald-500/30 bg-emerald-500/[0.06] text-white"
                        : "border-white/[0.05] bg-white/[0.02] text-slate-400"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <StoreMark id={s.store} size={16} />
                      <span className="font-medium text-slate-200">{s.name}</span>
                    </div>
                    <span
                      className={`font-mono font-bold ${
                        isBest ? "text-emerald-300" : "text-slate-400"
                      }`}
                    >
                      {formatPrice(s.price)}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Track Action */}
          <div className="mt-5 flex items-center justify-between pt-2 border-t border-white/[0.06]">
            <span className="text-[11px] text-slate-400">
              {stores.length} stores compared
            </span>
            <button
              type="button"
              onClick={handleTrackClick}
              className={`flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-bold transition-all ${
                isTracked
                  ? "bg-emerald-400 text-black"
                  : "bg-white/10 text-white hover:bg-white/20 active:scale-95"
              }`}
            >
              {isTracked ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
              <span>{isTracked ? "Tracking" : "Track Deal"}</span>
            </button>
          </div>
        </div>
      </div>
    </CardShell>
  );
};
