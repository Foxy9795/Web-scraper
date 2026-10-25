"use client";

import React, { useState } from "react";
import { Plus, Check, Zap, Sparkles } from "lucide-react";
import { CardShell } from "./CardShell";
import { StoreMark } from "../atoms";
import { useCurrency } from "@/context/CurrencyContext";
import { ProductImage } from "@/components/ProductImage";

export interface BentoProduct {
  id: string | number;
  title: string;
  brand?: string;
  category?: string;
  image: string;
  price: number;
  originalPrice: number;
  discountPercent?: number;
  store: string;
  stock?: number;
  /** false = out of stock; undefined = the store did not say */
  in_stock?: boolean;
  stores?: { store: string; name: string; price: number }[];
  history?: number[];
  low90?: number;
}

export const FlashCard: React.FC<{
  product: BentoProduct;
  onOpenQuickView?: (id: number) => void;
  onTrack?: (id: string | number) => void;
}> = ({ product, onOpenQuickView, onTrack }) => {
  const { formatPrice } = useCurrency();
  const [isTracked, setIsTracked] = useState(false);

  const discount =
    product.discountPercent ||
    Math.round(((product.originalPrice - product.price) / (product.originalPrice || 1)) * 100);

  const stockLeft = typeof product.stock === "number" && product.stock > 0 ? product.stock : null;
  const stockPct = stockLeft === null ? 0 : Math.min(100, Math.max(15, (stockLeft / 10) * 100));

  const handleTrackClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsTracked((prev) => !prev);
    onTrack?.(product.id);
  };

  return (
    <CardShell
      accent="amber"
      testId={`bento-flash-card-${product.id}`}
      className="flex flex-col p-5 cursor-pointer"
    >
      <div onClick={() => typeof product.id === "number" && onOpenQuickView?.(product.id)}>
        {/* Top Header Row (NO countdown timer, replaced with clean status pill) */}
        <div className="flex items-center justify-between mb-4">
          {(isTracked || (product.stores?.length ?? 0) > 0) && (
            <span className="flex items-center gap-1.5 rounded-full bg-amber-400/15 px-3 py-1 text-xs font-bold text-amber-300 ring-1 ring-amber-400/30">
              <Zap className="h-3.5 w-3.5 fill-amber-300 text-amber-300" />
              <span>{isTracked ? "TRACKING" : `${product.stores!.length} ${product.stores!.length === 1 ? "STORE" : "STORES"}`}</span>
            </span>
          )}
        </div>

        {/* Studio-Clean Product Showcase Container */}
        <div className="relative aspect-square w-full overflow-hidden rounded-2xl bg-white/[0.03] border border-white/5 group-hover:border-white/15 p-4 flex items-center justify-center">
          <ProductImage
            src={product.image}
            alt={product.title}
            category={product.category}
            transparent={false}
            className="h-full w-full object-contain transition-transform duration-700 group-hover:scale-105"
            containerClassName="w-full h-full flex items-center justify-center relative z-10"
          />
        </div>

        {/* Retailer Store Pill */}
        <div className="mt-4 flex items-center gap-2">
          <StoreMark id={product.store} size={18} />
          <span className="text-xs font-semibold capitalize text-slate-300">
            {product.store}
          </span>
        </div>

        {/* Product Title */}
        <h4 className="mt-1 text-lg font-bold text-white line-clamp-1 group-hover:text-amber-200 transition-colors">
          {product.title}
        </h4>

        {/* Price Display */}
        <div className="mt-2 flex flex-col">
          <span className="text-2xl font-black text-white tabular-nums tracking-tight">
            {formatPrice(product.price)}
          </span>
          {product.in_stock !== false && product.originalPrice > product.price && (
            <span className="text-xs text-slate-400 line-through tabular-nums mt-0.5">
              {formatPrice(product.originalPrice)}
            </span>
          )}
        </div>

        {/* Bottom Actions Row: Stock Indicator + Discount Badge & Track Button */}
        <div className="mt-5 flex items-end justify-between pt-2">
          {/* Stock Bar */}
          {stockLeft !== null ? (
            <div className="flex flex-col gap-1.5 w-28 shrink-0">
              <span className="text-xs font-bold text-amber-400">
                Only {stockLeft} left
              </span>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                <div
                  className="h-full rounded-full bg-amber-400 transition-all duration-500"
                  style={{ width: `${stockPct}%` }}
                />
              </div>
            </div>
          ) : (
            <div aria-hidden="true" />
          )}

          {/* Discount Pill + Track Action */}
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-amber-400 px-3 py-1 text-xs font-extrabold text-black shadow-md">
              -{discount}%
            </span>

            <button
              type="button"
              onClick={handleTrackClick}
              className={`flex h-9 w-9 items-center justify-center rounded-full border transition-all ${
                isTracked
                  ? "border-amber-400 bg-amber-400 text-black shadow-lg"
                  : "border-white/15 bg-white/10 text-white hover:border-white/30 hover:bg-white/20 active:scale-95"
              }`}
              title={isTracked ? "Tracking" : "Add to track list"}
            >
              {isTracked ? <Check className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </div>
    </CardShell>
  );
};
