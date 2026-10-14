"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import { ProductItem } from "@/lib/api";
import { Plus, Zap, ChevronLeft, ChevronRight, Package } from "lucide-react";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { StoreMark } from "@/components/pricehound/atoms";
import { ProductImage } from "./ProductImage";

interface ProductCardProps {
  product: ProductItem;
  currencySymbol: string;
  onQuickView?: (productId: number) => void;
}

const money = (v: number) => v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const ProductCardComponent: React.FC<ProductCardProps> = ({ product, currencySymbol, onQuickView }) => {
  const { currency, convertOrNative } = useCurrency();
  const { playClickSound, imageStagingStyle } = useSettings();
  const isWhiteStaging = imageStagingStyle === "scraped-white";

  const [activeImageIndex, setActiveImageIndex] = useState(0);

  const images = useMemo(() => {
    if (product.images && Array.isArray(product.images) && product.images.length > 0) return product.images;
    return product.image_url ? [product.image_url] : [];
  }, [product.images, product.image_url]);

  const activeImageUrl = images[activeImageIndex] || product.image_url;
  const hasMultipleImages = images.length > 1;

  const step = (dir: 1 | -1) => (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    playClickSound();
    setActiveImageIndex((prev) => (dir === 1 ? (prev < images.length - 1 ? prev + 1 : 0) : prev > 0 ? prev - 1 : images.length - 1));
  };

  const handleQuickGlance = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    playClickSound();
    if (onQuickView) onQuickView(product.id);
    else if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId: product.id } }));
  };

  // `best_price` is in the currency the list was requested in. It is null when no listing could be converted to it (no exchange rate);
  // then the cheapest listing's own price is shown in its own currency instead of a converted figure.
  const priceIsNative = product.best_price === null || product.best_price === undefined;
  const lowShown = priceIsNative
    ? convertOrNative(product.native_price ?? 0, product.native_currency || "USD", currency)
    : convertOrNative(product.best_price, product.display_currency || "USD", currency);
  const highShown = priceIsNative
    ? convertOrNative(product.native_original_price ?? product.original_price ?? 0, product.native_currency || "USD", currency)
    : convertOrNative(product.original_price_converted ?? product.best_price ?? 0, product.display_currency || "USD", currency);
  const lowPrice = lowShown.value;
  const highPrice = highShown.value;
  const priceSymbol = lowShown.converted ? currencySymbol : getCurrencySymbol(lowShown.currency);
  const showList = lowPrice > 0 && highPrice > lowPrice && highShown.currency === lowShown.currency;

  const isOutOfStock = product.in_stock === false;
  const discountPercent = Math.round(product.discount_percent || 0);

  const storeName = product.store_name || product.store_domain || "Store";
  const storeSlug = product.store_slug || product.store_domain?.split(".")[0] || "store";

  // "Lowest in 90 days" is only ever sent by the backend with 3+ readings over 7+ days behind it.
  const isLowest = product.is_lowest_in_90_days || product.is_all_time_low;
  const storesText = `${product.store_count} ${product.store_count === 1 ? "store" : "stores"}`;

  return (
    <div className="rounded-[28px] flex flex-col justify-between h-full group relative overflow-hidden transition-all duration-300 border bg-[var(--surface)] border-[var(--border)] hover:border-[var(--accent)] shadow-sm hover:shadow-xl p-5">
      <div>
        <div className="flex items-center justify-between gap-2 mb-3 min-h-[28px]">
          {isOutOfStock ? (
            <span className="pd-chip pd-chip--warn">Out of stock</span>
          ) : isLowest ? (
            <span className="pd-chip pd-chip--down">
              <Zap className="w-3.5 h-3.5" aria-hidden="true" />
              Lowest in 90 days
            </span>
          ) : discountPercent > 0 && showList ? (
            <span className="pd-chip pd-chip--flat">{discountPercent}% below list price</span>
          ) : (
            <span />
          )}
        </div>

        <Link
          href={`/products/${product.id}`}
          onClick={() => {
            playClickSound();
            if (typeof window !== "undefined") sessionStorage.setItem("pricehound_catalog_scroll", String(window.scrollY));
          }}
          className="block group/link cursor-pointer rounded-2xl"
        >
          <div
            className={`relative aspect-square w-full overflow-hidden rounded-2xl flex items-center justify-center my-2 group/pod ${
              isWhiteStaging ? "bg-white p-5" : "bg-[var(--surface-elevated)] border border-[var(--border)] p-4"
            }`}
          >
            {activeImageUrl ? (
              <ProductImage
                key={activeImageUrl}
                src={activeImageUrl}
                alt={product.title}
                category={product.category}
                transparent={false}
                className="max-h-full max-w-full object-contain transition-transform duration-500 group-hover:scale-105"
                containerClassName="w-full h-full flex items-center justify-center relative z-10"
              />
            ) : (
              <div className="flex flex-col items-center gap-2 text-[var(--foreground-muted)]">
                <Package className="w-9 h-9 opacity-70" aria-hidden="true" />
                <span className="text-xs font-semibold">No photo yet</span>
              </div>
            )}

            {hasMultipleImages && (
              <>
                <button type="button" aria-label="Previous photo" onClick={step(-1)} className="absolute left-2 top-1/2 -translate-y-1/2 z-30 w-9 h-9 rounded-full bg-black/70 text-white flex items-center justify-center opacity-100 sm:opacity-0 sm:group-hover/pod:opacity-100 focus-visible:opacity-100 transition-opacity shadow">
                  <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                </button>
                <button type="button" aria-label="Next photo" onClick={step(1)} className="absolute right-2 top-1/2 -translate-y-1/2 z-30 w-9 h-9 rounded-full bg-black/70 text-white flex items-center justify-center opacity-100 sm:opacity-0 sm:group-hover/pod:opacity-100 focus-visible:opacity-100 transition-opacity shadow">
                  <ChevronRight className="w-4 h-4" aria-hidden="true" />
                </button>
              </>
            )}
          </div>

          <div className="mt-3.5 flex items-center gap-2 min-w-0">
            <StoreMark id={storeSlug} size={18} />
            <span className="text-xs font-semibold capitalize text-[var(--foreground-muted)] truncate">{storeName}</span>
            {product.store_count > 1 && <span className="text-[11px] text-[var(--foreground-muted)] font-medium whitespace-nowrap">+{product.store_count - 1} more</span>}
          </div>

          <h4 className="mt-1 text-base sm:text-lg font-bold text-[var(--foreground)] line-clamp-2 min-h-[2.8em] leading-snug">{product.title}</h4>

          <div className="mt-2 flex flex-col">
            {lowPrice > 0 ? (
              <>
                <span className="text-2xl sm:text-3xl font-black text-[var(--foreground)] tabular-nums tracking-tight break-words">
                  {priceSymbol}
                  {money(lowPrice)}
                </span>
                {showList && (
                  <span className="text-xs text-[var(--foreground-muted)] tabular-nums mt-0.5">
                    <span className="sr-only">List price </span>
                    <s>
                      {priceSymbol}
                      {money(highPrice)}
                    </s>
                  </span>
                )}
              </>
            ) : (
              <span className="text-xl font-extrabold text-[var(--foreground-muted)] leading-[2.1rem]">No price yet</span>
            )}
          </div>
        </Link>
      </div>

      <div className="mt-5 flex items-center justify-between gap-2 pt-3 border-t border-[var(--border)]">
        <span className="text-sm font-semibold text-[var(--foreground-muted)]">{isOutOfStock ? "Out of stock" : `Sold at ${storesText}`}</span>
        <button
          type="button"
          onClick={handleQuickGlance}
          aria-label={`Quick view: ${product.title}`}
          title="Quick view"
          className="flex h-10 w-10 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--pill-bg)] text-[var(--foreground)] hover:border-[var(--accent)] active:scale-95 transition-all cursor-pointer"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};

export const ProductCard = React.memo(ProductCardComponent);
