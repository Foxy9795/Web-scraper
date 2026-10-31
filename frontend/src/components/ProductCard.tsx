"use client";

import { AnimatedPrice } from "@/components/AnimatedPrice";
import React, { useState, useMemo } from "react";
import { rememberCard } from "@/lib/cardMorph";
import Link from "next/link";
import { ProductItem } from "@/lib/api";
import { Plus, Zap, Sparkles, ChevronLeft, ChevronRight, CheckCircle2, Flame } from "lucide-react";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { StoreMark } from "@/components/pricehound/atoms";
import { ProductImage } from "./ProductImage";
import { shouldStage } from "@/lib/stagedImage";
import { fetchProductDetail } from "@/lib/api";

interface ProductCardProps {
  product: ProductItem;
  currencySymbol: string;
  onQuickView?: (productId: number) => void;
  /** the first cards of the catalog load their picture at once */
  eager?: boolean;
}

const ProductCardComponent: React.FC<ProductCardProps> = ({
  product,
  currencySymbol,
  onQuickView,
  eager = false,
}) => {
  const { currency, convertOrNative } = useCurrency();
  const { backgroundColor, playClickSound, imageStagingStyle, theme } = useSettings();
  const isLightMode = isColorLight(backgroundColor);
  const isWhiteStaging = imageStagingStyle === "scraped-white";
  const isStaged = shouldStage(imageStagingStyle);   // the backend paints the photo on the theme background: the pod must be that same colour, with no padding or CSS shadow

  const [activeImageIndex, setActiveImageIndex] = useState(0);

  const [failedImages, setFailedImages] = useState<string[]>([]);
  const images = useMemo(() => {
    const all = product.images && Array.isArray(product.images) && product.images.length > 0
      ? product.images
      : product.image_url ? [product.image_url] : [];
    const usable = all.filter((u) => !failedImages.includes(u));
    return usable;
  }, [product.images, product.image_url, failedImages]);

  const activeImageUrl = images[activeImageIndex] || images[0];
  const hasMultipleImages = images.length > 1;

  const handlePrevImage = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    playClickSound();
    setActiveImageIndex((prev) => (prev > 0 ? prev - 1 : images.length - 1));
  };

  const handleNextImage = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    playClickSound();
    setActiveImageIndex((prev) => (prev < images.length - 1 ? prev + 1 : 0));
  };

  const handleQuickGlance = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    playClickSound();
    if (onQuickView) {
      onQuickView(product.id);
    } else if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("open-quick-view", { detail: { productId: product.id } })
      );
    }
  };

  // Dynamic real prices from database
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

  const isOutOfStock = product.in_stock === false;
  const discountPercent = Math.round(product.discount_percent || 0);

  // Dynamic real store identity from database
  const storeName = product.store_name || "Verified Retailer";
  const storeSlug = product.store_slug || product.store_domain?.split(".")[0] || "amazon";

  // Stock / Availability Bar (Derived dynamically from real store availability and deal status)
  const isLowest = product.is_lowest_in_90_days || product.is_all_time_low;
  const availabilityText = isOutOfStock
    ? "Out of Stock"
    : isLowest
      ? "90-Day Low"
      : `${product.store_count} ${product.store_count === 1 ? "store" : "stores"} tracked`;

  const progressPct = isOutOfStock ? 0 : Math.min(100, Math.max(25, (product.store_count / 6) * 100));

  return (
    <div
      className={`rounded-[28px] sm:rounded-[32px] flex flex-col justify-between h-full group relative overflow-hidden transition-all duration-300 border ${
        isLightMode
          ? "bg-white border-black/[0.08] hover:border-black/20 shadow-sm hover:shadow-xl"
          : "bg-[#111217] border-white/10 hover:border-white/20 shadow-xl hover:shadow-2xl hover:-translate-y-1"
      } p-5 select-none`}
    >
      <div>
        {/* Top Header Row (NO countdown timer, clean status pill matching photo) */}
        <div className="flex items-center justify-between mb-3">
          {isOutOfStock ? (
            <span className="flex items-center gap-1.5 rounded-full bg-zinc-800/80 px-3 py-1 text-xs font-semibold text-zinc-400 ring-1 ring-white/10">
              <span>Out of Stock</span>
            </span>
          ) : product.deal_rating === "STEAL" ? (
            <span className="flex items-center gap-1.5 rounded-full bg-rose-500/15 px-3 py-1 text-xs font-bold text-rose-300 ring-1 ring-rose-500/30">
              <Flame className="w-3.5 h-3.5 fill-rose-300 text-rose-300" />
              <span>Big drop</span>
            </span>
          ) : isLowest ? (
            <span className="flex items-center gap-1.5 rounded-full bg-amber-400/15 px-3 py-1 text-xs font-bold text-amber-300 ring-1 ring-amber-400/30">
              <Zap className="w-3.5 h-3.5 fill-amber-300 text-amber-300" />
              <span>LOWEST IN 90 DAYS</span>
            </span>
          ) : (
            <span className="flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-3 py-1 text-xs font-bold text-emerald-300 ring-1 ring-emerald-500/30">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>TRACKED</span>
            </span>
          )}
        </div>

        {/* Studio-Clean Crisp White Product Pod Container */}
        <Link
          href={`/products/${product.id}`}
          data-card-id={product.id}
          // The product is fetched as soon as the pointer or a finger is on the card, so the page has its data when the click lands.
          onMouseEnter={() => void fetchProductDetail(product.id, currency).catch(() => undefined)}
          onFocus={() => void fetchProductDetail(product.id, currency).catch(() => undefined)}
          onTouchStart={() => void fetchProductDetail(product.id, currency).catch(() => undefined)}
          onClick={(e) => {
            playClickSound();
            rememberCard(product.id, e.currentTarget.firstElementChild, e.currentTarget.querySelector("[data-card-price]"), e);
            if (typeof window !== "undefined") {
              sessionStorage.setItem("pricehound_catalog_scroll", String(window.scrollY));
            }
          }}
          className="block group/link cursor-pointer"
        >
          <div
            className={`relative aspect-square w-full overflow-hidden rounded-2xl flex items-center justify-center my-2 group/pod transition-all duration-300 ${
              isStaged
                ? ""
                : isWhiteStaging
                  ? "bg-white p-5 shadow-inner"
                  : "bg-white/[0.03] border border-white/5 group-hover:border-white/15 p-4"
            }`}
            style={isStaged ? { background: "var(--background)" } : undefined}
          >
            {activeImageUrl ? (
              <ProductImage
                key={activeImageUrl}
                src={activeImageUrl}
                alt={product.title}
                category={product.category}
                transparent={false}
                maxWidth={640}
                priority={eager}
                onFailed={(u) => setFailedImages((prev) => (prev.includes(u) ? prev : [...prev, u]))}
                staged={isStaged ? { productId: product.id, theme, size: 640 } : undefined}
                className={isStaged ? "w-full h-full object-cover" : "max-h-full max-w-full object-contain"}
                containerClassName="w-full h-full flex items-center justify-center relative z-10"
              />
            ) : (
              <div className="text-zinc-500 text-xs font-mono uppercase tracking-wider">Image Unavailable</div>
            )}

            {/* Carousel navigation controls if multi-image */}
            {hasMultipleImages && (
              <>
                <div
                  role="button"
                  tabIndex={0}
                  aria-label="Previous image"
                  onClick={handlePrevImage}
                  onKeyDown={(e) => e.key === "Enter" && handlePrevImage(e as any)}
                  className="absolute left-2 top-1/2 -translate-y-1/2 z-30 w-7 h-7 rounded-full bg-black/70 hover:bg-black/90 text-white flex items-center justify-center opacity-0 group-hover/pod:opacity-100 transition-all cursor-pointer shadow"
                >
                  <ChevronLeft className="w-4 h-4" />
                </div>
                <div
                  role="button"
                  tabIndex={0}
                  aria-label="Next image"
                  onClick={handleNextImage}
                  onKeyDown={(e) => e.key === "Enter" && handleNextImage(e as any)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 z-30 w-7 h-7 rounded-full bg-black/70 hover:bg-black/90 text-white flex items-center justify-center opacity-0 group-hover/pod:opacity-100 transition-all cursor-pointer shadow"
                >
                  <ChevronRight className="w-4 h-4" />
                </div>
              </>
            )}
          </div>

          {/* Real Retailer Store Pill From Database */}
          <div className="mt-3.5 flex items-center gap-2">
            <StoreMark id={storeSlug} size={24} />
            <span className="text-xs font-semibold capitalize text-slate-300">
              {storeName}
            </span>
            {product.store_count > 1 && (
              <span className="text-[11px] text-zinc-500 font-medium">
                +{product.store_count - 1} more
              </span>
            )}
          </div>

          {/* Product Title */}
          <h4 className="mt-1 text-base sm:text-lg font-bold text-white line-clamp-1 group-hover/link:text-amber-200 transition-colors leading-snug">
            {product.title}
          </h4>

          {/* Price Block */}
          <div data-card-price className="mt-2 flex flex-col">
            {isOutOfStock ? (
              <span className="text-lg sm:text-xl font-bold text-zinc-400 tracking-tight">Out of stock</span>
            ) : (
              <span className="text-2xl sm:text-3xl font-black text-white tabular-nums tracking-tight">
                {priceSymbol}{lowPrice > 0 ? <AnimatedPrice value={lowPrice} format={(n) => n.toLocaleString(undefined, cheapDigits(n))} /> : "N/A"}
              </span>
            )}
            {!isOutOfStock && highPrice > lowPrice && (
              <span className="text-xs text-slate-400 line-through tabular-nums mt-0.5">
                {priceSymbol}{highPrice.toLocaleString(undefined, cheapDigits(Math.min(lowPrice, highPrice)))}
              </span>
            )}
          </div>
        </Link>
      </div>

      {/* Bottom Action Row: Dynamic Stock/Availability Bar + Real Discount Badge & Circular + Button */}
      <div className="mt-5 flex items-end justify-between pt-2 border-t border-white/[0.06]">
        {/* Availability Track */}
        <div className="flex flex-col gap-1.5 w-28 shrink-0">
          <span className="text-xs font-bold text-amber-400">
            {availabilityText}
          </span>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-amber-400 transition-all duration-500"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>

        {/* Discount Pill + Circular + Action Button */}
        <div className="flex items-center gap-2">
          {discountPercent > 0 && !isOutOfStock && (
            <span className="rounded-full bg-[#f5b82e] px-3.5 py-1 text-xs font-extrabold text-black shadow-md">
              -{discountPercent}%
            </span>
          )}

          <div
            role="button"
            tabIndex={0}
            onClick={handleQuickGlance}
            onKeyDown={(e) => e.key === "Enter" && handleQuickGlance(e as any)}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white hover:border-white/30 hover:bg-white/20 active:scale-95 transition-all cursor-pointer shadow"
            title="Quick View & Price Trajectory"
          >
            <Plus className="h-4 w-4" />
          </div>
        </div>
      </div>
    </div>
  );
};

/** Whole numbers for large prices, cents for small ones: "$1 $1" must not hide that a price fell from $1.36 to $1.06. */
const cheapDigits = (amount: number) => (amount < 10 ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { minimumFractionDigits: 0, maximumFractionDigits: 0 });

export const ProductCard = React.memo(ProductCardComponent);
