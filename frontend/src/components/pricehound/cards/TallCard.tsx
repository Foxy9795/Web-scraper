"use client";

import React, { useState } from "react";
import { Sparkles, BellRing, Check } from "lucide-react";
import { CardShell } from "./CardShell";
import { ProductPod, SavingsBadge } from "../atoms";
import { BentoProduct } from "./FlashCard";
import { useCurrency } from "@/context/CurrencyContext";

export const TallCard: React.FC<{
  product: BentoProduct;
  onOpenQuickView?: (id: number) => void;
  onTrack?: (id: string | number) => void;
}> = ({ product, onOpenQuickView, onTrack }) => {
  const { formatPrice } = useCurrency();
  const [targetPrice, setTargetPrice] = useState(Math.round(product.price * 0.9));
  const [isAlertSet, setIsAlertSet] = useState(false);

  const discount =
    product.discountPercent ||
    Math.round(((product.originalPrice - product.price) / (product.originalPrice || 1)) * 100);

  const minRange = Math.round(product.price * 0.7);
  const maxRange = product.price;

  const handleAlertClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsAlertSet(true);
    onTrack?.(product.id);
    setTimeout(() => setIsAlertSet(false), 2500);
  };

  return (
    <CardShell
      accent="emerald"
      testId={`bento-tall-card-${product.id}`}
      className="flex flex-col justify-between p-5 sm:p-6 cursor-pointer"
    >
      <div onClick={() => typeof product.id === "number" && onOpenQuickView?.(product.id)}>
        {/* Studio Product Pod with Floating Badges */}
        <ProductPod
          src={product.image}
          alt={product.title}
          className="aspect-square sm:aspect-[4/5] w-full"
          imgClassName="p-6 transition-transform duration-700 group-hover:scale-105"
        >
          {/* Discount Badge */}
          <div className="absolute left-3 top-3 z-10">
            <SavingsBadge pct={discount} size="md" />
          </div>

          {/* Historic Low Tag */}
          <span className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-full bg-[#0A0B0E]/90 backdrop-blur-md px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-emerald-300 ring-1 ring-white/10">
            <Sparkles className="h-3 w-3" />
            <span>Historic Low</span>
          </span>
        </ProductPod>

        {/* Product Details */}
        <div className="mt-5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">
            {product.brand || "Editor's Choice"}
          </span>
          <h4 className="mt-1 text-lg font-bold text-white group-hover:text-emerald-300 transition-colors line-clamp-2">
            {product.title}
          </h4>

          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl font-black text-white tabular-nums tracking-tight">
              {formatPrice(product.price)}
            </span>
            {product.in_stock !== false && product.originalPrice > product.price && (
              <span className="text-xs text-slate-400 line-through tabular-nums">
                {formatPrice(product.originalPrice)}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Target Price Alert Slider Hub */}
      <div className="mt-6 pt-4 border-t border-white/[0.06]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between text-xs mb-2">
          <span className="text-slate-400 font-medium">Alert Target:</span>
          <span className="font-bold text-emerald-300 font-mono">
            {formatPrice(targetPrice)}
          </span>
        </div>

        <input
          type="range"
          min={minRange}
          max={maxRange}
          value={targetPrice}
          onChange={(e) => setTargetPrice(Number(e.target.value))}
          className="w-full h-1.5 bg-white/10 rounded-lg appearance-none cursor-pointer accent-emerald-400"
        />

        <button
          type="button"
          onClick={handleAlertClick}
          className={`mt-4 flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-xs font-bold transition-all ${
            isAlertSet
              ? "bg-emerald-400 text-black shadow-lg"
              : "border border-white/15 bg-white/5 text-white hover:bg-white/10 active:scale-[0.98]"
          }`}
        >
          {isAlertSet ? (
            <>
              <Check className="h-3.5 w-3.5" />
              <span>Target Alert Saved!</span>
            </>
          ) : (
            <>
              <BellRing className="h-3.5 w-3.5 text-emerald-400" />
              <span>Notify Below {formatPrice(targetPrice)}</span>
            </>
          )}
        </button>
      </div>
    </CardShell>
  );
};
