"use client";

import { conditionLabel } from "@/lib/condition";
import React, { useState } from "react";
import { motion } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl, API_BASE, getAuthHeaders } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { ProductImage } from "@/components/ProductImage";
import { shouldStage } from "@/lib/stagedImage";
import { reviewsLine } from "@/lib/reviews";
import { dedupeImages } from "@/lib/imageKey";
import { AddToGroupModal } from "@/components/AddToGroupModal";
import { ImageZoomModal } from "@/components/ImageZoomModal";
import { Sparkles, Flame, Info, ExternalLink, Share2, Check, ShieldCheck, FolderPlus, Heart, ChevronLeft, ChevronRight, ZoomIn, AlertCircle } from "lucide-react";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";
import { cleanStoreUrl } from "@/lib/urlUtils";

interface ProductHeroProps {
  product: ProductDetail;
  bestListing?: StoreListing;
  currency: string;
  currencySymbol: string;
  themeConfig: any;
  isLightMode: boolean;
  animationStyle: string;
  springTransition: any;
  onInspectListing: (listing: StoreListing) => void;
}

export function ProductHero({
  product,
  bestListing,
  currency,
  currencySymbol,
  themeConfig,
  isLightMode,
  animationStyle,
  springTransition,
  onInspectListing,
}: ProductHeroProps) {
  const { convertOrNative } = useCurrency();
  const { imageStagingStyle, playClickSound, theme } = useSettings();
  const isWhiteStaging = imageStagingStyle === "scraped-white";
  const isStaged = shouldStage(imageStagingStyle);   // staged photo: the canvas is the theme background itself, no padding, no overlay, no CSS shadow
  const [copiedShare, setCopiedShare] = useState(false);
  const [isAddToGroupOpen, setIsAddToGroupOpen] = useState(false);
  const [isZoomOpen, setIsZoomOpen] = useState(false);
  const [inWishlist, setInWishlist] = useState(false);
  const [wishlistLoading, setWishlistLoading] = useState(false);
  const [activeImageIndex, setActiveImageIndex] = useState(0);

  const [failedImages, setFailedImages] = useState<string[]>([]);
  const markImageFailed = React.useCallback((src: string) => setFailedImages((prev) => (prev.includes(src) ? prev : [...prev, src])), []);

  // One entry per picture (the same photo at two sizes/qualities is one), minus the ones that could not be loaded, so "3 / 12" matches what can be seen.
  // The stored gallery is put in front-photo-first order once per product (remembered in this browser), never on every render.
  const [reordered, setReordered] = useState<string[] | null>(null);
  React.useEffect(() => {
    if (!product.id || (product.images?.length ?? 0) < 2) return;
    const key = `pricehound_gallery_ordered_${product.id}`;
    try {
      if (localStorage.getItem(key)) return;
    } catch {
      /* private mode: fall through, the call is idempotent */
    }
    let cancelled = false;
    fetch(`${API_BASE}/products/${product.id}/reorder-images`, { method: "POST", headers: getAuthHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data || cancelled) return;
        try {
          localStorage.setItem(key, "1");
        } catch {
          /* ignore */
        }
        if (data.changed && Array.isArray(data.images) && data.images.length) setReordered(data.images);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [product.id, product.images]);

  const images = React.useMemo(() => {
    const source = reordered ?? product.images;
    const all = source && Array.isArray(source) && source.length > 0 ? source : product.image_url ? [product.image_url] : [];
    const working = dedupeImages(all).filter((u) => !failedImages.includes(u));
    return working.length > 0 ? working.slice(0, 12) : [];
  }, [product.images, product.image_url, failedImages, reordered]);

  const activeImageUrl = images[Math.min(activeImageIndex, Math.max(0, images.length - 1))];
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

  const getImageCanvasBackground = () => {
    if (isStaged) {
      return "var(--background)";
    }
    if (isWhiteStaging) {
      return "#ffffff";
    }

    if (isLightMode) {
      switch (imageStagingStyle) {
        case "spotlight":
          return `radial-gradient(circle at 50% 50%, ${themeConfig.glowColor} 0%, rgba(241, 245, 249, 0.85) 60%, rgba(255, 255, 255, 0.98) 100%)`;
        case "pedestal":
          return "linear-gradient(180deg, rgba(255, 255, 255, 0.95) 0%, rgba(241, 245, 249, 0.75) 65%, rgba(203, 213, 225, 0.9) 100%)";
        case "minimal":
          return "rgba(0, 0, 0, 0.03)";
        case "none":
          return "transparent";
        default:
          return "#ffffff";
      }
    }

    switch (imageStagingStyle) {
      case "spotlight":
        return `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, rgba(20, 24, 33, 0.4) 55%, rgba(0, 0, 0, 0.75) 100%)`;
      case "pedestal":
        return "linear-gradient(180deg, rgba(255, 255, 255, 0.08) 0%, rgba(20, 24, 33, 0.5) 60%, rgba(0, 0, 0, 0.88) 100%)";
      case "minimal":
        return "rgba(255, 255, 255, 0.03)";
      case "none":
        return "transparent";
      default:
        return themeConfig.imageBackdropGradient;
    }
  };

  const handleToggleWishlist = async () => {
    setWishlistLoading(true);
    try {
      if (inWishlist) {
        const res = await fetch(`${API_BASE}/wishlist/${product.id}`, {
          method: "DELETE",
          headers: getAuthHeaders(),
        });
        if (res.ok) setInWishlist(false);
      } else {
        const res = await fetch(`${API_BASE}/wishlist`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...getAuthHeaders() },
          body: JSON.stringify({ product_id: product.id }),
        });
        if (res.ok) setInWishlist(true);
      }
    } catch (e) {
      console.warn("Wishlist toggle error", e);
    } finally {
      setWishlistLoading(false);
    }
  };

  const handleShareChart = () => {
    if (typeof window !== "undefined") {
      const shareUrl = `${window.location.origin}/share/price/${product.id}`;
      navigator.clipboard.writeText(shareUrl);
      setCopiedShare(true);
      setTimeout(() => setCopiedShare(false), 2000);
    }
  };

  const isAllTimeLow = bestListing?.deal_metrics?.is_all_time_low || false;
  const isLowest90d = bestListing?.deal_metrics?.is_lowest_in_90_days || false;
  const confidenceLabel = bestListing?.deal_metrics?.confidence_label;
  const verifiedScrapes = bestListing?.deal_metrics?.verified_scrape_count;
  const hasInStockListing = product.listings?.some((l) => Boolean(l.in_stock) && (l.native_price || l.converted_price));
  const isOutOfStock = product.in_stock === false || (!bestListing?.in_stock && !hasInStockListing);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 mb-10 pb-10 border-b border-white/5">
      {/* Image Showcase Column */}
      <div className="lg:col-span-5 flex flex-col gap-3">
        <motion.div
          whileHover={animationStyle === "reduced" ? {} : { scale: 1.01 }}
          transition={springTransition}
          className={`${isStaged ? "rounded-3xl aspect-square border border-white/5" : "apple-glass rounded-3xl p-8 border shadow-2xl"} flex items-center justify-center relative overflow-hidden group transition-all duration-500 ${
            isStaged
              ? ""
              : isWhiteStaging
              ? "border-black/10 shadow-[inset_0_0_0_1px_rgba(0,0,0,0.06),0_8px_32px_rgba(0,0,0,0.12)] bg-white"
              : imageStagingStyle === "none"
              ? "border-transparent bg-transparent"
              : `${themeConfig.imageBorderAccent}`
          }`}
          style={{
            background: getImageCanvasBackground(),
          }}
        >
          {/* Pedestal Reflective Base Line */}
          {!isStaged && imageStagingStyle === "pedestal" && (
            <div
              className={`absolute bottom-3 left-10 right-10 h-1.5 rounded-full pointer-events-none ${
                isLightMode
                  ? "bg-gradient-to-r from-transparent via-slate-400/40 to-transparent blur-[1px]"
                  : "bg-gradient-to-r from-transparent via-white/30 to-transparent blur-[1px]"
              }`}
            />
          )}

          {/* Themed Ambient Spotlight */}
          {!isStaged && imageStagingStyle === "spotlight" && (
            <div
              className="absolute inset-0 pointer-events-none rounded-3xl opacity-75 group-hover:opacity-100 transition-opacity duration-500"
              style={{
                background: `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, transparent 68%)`,
              }}
            />
          )}

          {/* Click to Zoom Overlay Button (Top Right) */}
          <button
            type="button"
            aria-label="Click to zoom image"
            onClick={(e) => {
              e.stopPropagation();
              playClickSound();
              setIsZoomOpen(true);
            }}
            style={{ color: "#ffffff", backgroundColor: "rgba(15, 23, 42, 0.88)" }}
            className="absolute top-3.5 right-3.5 z-20 px-3 py-1.5 rounded-full border border-white/20 backdrop-blur-md flex items-center gap-1.5 text-xs font-semibold shadow-lg opacity-100 sm:opacity-0 sm:group-hover:opacity-100 focus-visible:opacity-100 transition-all duration-200 hover:scale-105 active:scale-95"
          >
            <ZoomIn className="w-3.5 h-3.5 text-emerald-400" />
            <span style={{ color: "#ffffff" }}>Click to Zoom</span>
          </button>

          {activeImageUrl ? (
            <div
              onClick={() => {
                playClickSound();
                setIsZoomOpen(true);
              }}
              className="w-full h-full flex items-center justify-center cursor-zoom-in relative z-10"
              title="Click to zoom image in high resolution"
            >
              <ProductImage
                key={activeImageUrl}
                src={activeImageUrl}
                onFailed={markImageFailed}
                alt={`${product.title} - image ${activeImageIndex + 1}`}
                category={product.category}
                transparent={false}
                staged={isStaged ? { productId: product.id, theme, size: 960 } : undefined}
                className={isStaged ? "w-full h-full object-cover relative z-10" : `max-h-[420px] sm:max-h-[460px] max-w-full object-contain relative z-10 group-hover:scale-105 transition-transform duration-500 ease-out ${
                  isWhiteStaging ? "filter-none" : "filter drop-shadow-2xl"
                }`}
                containerClassName="w-full h-full flex items-center justify-center relative z-10"
              />
            </div>
          ) : (
            <div className="text-zinc-600 font-mono text-sm relative z-10">No Image Available</div>
          )}

          {/* Carousel Arrows on Hero Image */}
          {hasMultipleImages && (
            <>
              <button
                type="button"
                aria-label="Previous product image"
                onClick={handlePrevImage}
                style={{ color: "#ffffff" }}
                className="absolute left-3 top-1/2 -translate-y-1/2 z-20 w-10 h-10 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 backdrop-blur-md flex items-center justify-center shadow-xl opacity-0 group-hover:opacity-100 transition-all duration-200 hover:scale-110 active:scale-95"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>

              <button
                type="button"
                aria-label="Next product image"
                onClick={handleNextImage}
                style={{ color: "#ffffff" }}
                className="absolute right-3 top-1/2 -translate-y-1/2 z-20 w-10 h-10 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 backdrop-blur-md flex items-center justify-center shadow-xl opacity-0 group-hover:opacity-100 transition-all duration-200 hover:scale-110 active:scale-95"
              >
                <ChevronRight className="w-5 h-5" />
              </button>

              {/* Current Image Indicator Badge */}
              <div className="absolute bottom-3.5 right-4 z-20 px-2.5 py-1 rounded-full bg-black/75 backdrop-blur-md text-xs font-mono font-bold text-white/90 border border-white/10 shadow-sm">
                {activeImageIndex + 1} / {images.length}
              </div>
            </>
          )}
        </motion.div>

        {/* Multi-Image Thumbnail Gallery Strip */}
        {hasMultipleImages && (
          <div className="flex items-center gap-2.5 overflow-x-auto py-1 px-1 scrollbar-thin scrollbar-thumb-white/10">
            {images.map((imgUrl, idx) => (
              <button
                key={imgUrl}
                type="button"
                aria-label={`View photo ${idx + 1}`}
                onClick={() => {
                  playClickSound();
                  setActiveImageIndex(idx);
                }}
                className={`relative w-16 h-16 sm:w-20 sm:h-20 rounded-2xl overflow-hidden border flex-shrink-0 ${isStaged ? "" : "p-1.5"} transition-all duration-200 ${
                  idx === activeImageIndex
                    ? "border-emerald-500 ring-2 ring-emerald-500/40 shadow-lg scale-105 bg-white/10"
                    : "border-white/10 hover:border-white/30 opacity-60 hover:opacity-100 bg-black/30"
                }`}
              >
                <ProductImage
                  src={imgUrl}
                  onFailed={markImageFailed}
                  alt={`${product.title} thumb ${idx + 1}`}
                  category={product.category}
                  transparent={false}
                  staged={isStaged ? { productId: product.id, theme, size: 160 } : undefined}
                  className={isStaged ? "w-full h-full object-cover" : "w-full h-full object-contain"}
                />
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Details & Live Best Price Column */}
      <div className="lg:col-span-7 flex flex-col justify-between">
        <div>
          {/* Category & Brand Pills */}
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <span
              className={`text-xs font-bold uppercase tracking-wider px-3 py-1 rounded-full border ${themeConfig.accentBg} ${themeConfig.accentText} ${themeConfig.accentBorder}`}
            >
              {product.category || "General"}
            </span>
            {product.brand && (
              <span className="text-xs font-medium text-zinc-300 apple-glass-pill px-3 py-1 rounded-full">
                {product.brand}
              </span>
            )}
            <button
              type="button"
              onClick={handleShareChart}
              aria-label="Copy public shareable price-history chart link"
              className="ml-auto apple-button apple-glass-pill inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium text-zinc-300 hover:text-white transition-all"
            >
              {copiedShare ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Share2 className="w-3.5 h-3.5 text-sky-400" />}
              <span>{copiedShare ? "Link Copied!" : "Share Chart"}</span>
            </button>
          </div>

          <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight leading-snug mb-6">
            {product.title}
          </h1>

          {/* Best Price Spotlight with Price, MRP and Discount % */}
          {bestListing && (bestListing.converted_price != null || bestListing.native_price != null) ? (
            <motion.div
              whileHover={animationStyle === "reduced" ? {} : { scale: 1.015 }}
              transition={springTransition}
              className={`apple-glass rounded-3xl p-6 mb-6 border ${themeConfig.accentBorder} shadow-2xl relative overflow-hidden`}
            >
              <div
                className="absolute top-0 right-0 w-32 h-32 rounded-full blur-2xl pointer-events-none"
                style={{ background: themeConfig.glowColor }}
              />

              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                {isOutOfStock ? (
                  <div className="text-xs font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 text-amber-400" />
                    <span>Out of Stock / Currently Unavailable</span>
                  </div>
                ) : (
                  <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                    <Sparkles className={`w-3.5 h-3.5 ${themeConfig.accentText}`} />
                    <span>Lowest Tracked Price</span>
                  </div>
                )}

                <div className="flex items-center gap-2">
                  {isOutOfStock ? (
                    <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-black bg-zinc-900/90 text-amber-400 border border-amber-500/40 shadow-sm">
                      OUT OF STOCK
                    </span>
                  ) : isAllTimeLow ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-black bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm">
                      <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
                      <span>Lowest this store has shown</span>
                    </span>
                  ) : isLowest90d ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-500/20 text-sky-300 border border-sky-500/40">
                      90-Day Low
                    </span>
                  ) : null}

                  {!isOutOfStock && bestListing.discount_percent && bestListing.discount_percent > 0 ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-black bg-rose-500/20 text-rose-300 border border-rose-500/40 shadow-sm animate-pulse">
                      <Flame className="w-3.5 h-3.5 text-rose-400" />
                      <span>-{Math.round(bestListing.discount_percent)}% OFF</span>
                    </span>
                  ) : null}
                </div>
              </div>

              {/* Massive Bold Price Display with Clean Layout */}
              {(() => {
                const bestNativePrice = bestListing?.native_price ?? bestListing?.converted_price ?? 0;
                const bestNativeCurr = bestListing?.native_currency || "USD";
                // In the display currency when there is an exchange rate; otherwise the store's own price in its own currency (never a guessed conversion).
                const bestShown = convertOrNative(bestNativePrice, bestNativeCurr, currency);
                const displayBestPrice = bestShown.value;
                const shownSymbol = bestShown.converted ? currencySymbol : getCurrencySymbol(bestShown.currency);

                const bestNativeMrp = bestListing?.native_original_price ?? bestListing?.native_price ?? bestListing?.converted_original_price ?? bestListing?.converted_price ?? 0;
                const displayBestMrp = convertOrNative(bestNativeMrp, bestNativeCurr, currency).value;

                return (
                  <div className="flex flex-wrap items-baseline gap-6 mt-2">
                    {isOutOfStock ? (
                      <div className="flex flex-col">
                        <div className="text-3xl sm:text-4xl lg:text-5xl font-black text-amber-400 tracking-tight font-mono">
                          Currently Unavailable
                        </div>
                        <span className="text-xs text-zinc-500 mt-1">No store has it right now. The last listed price stays in the store table below, marked out of stock, and is not counted as a price you can pay.</span>
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-col">
                          <div className="flex items-baseline gap-1">
                            <span className={`text-2xl sm:text-3xl font-extrabold ${themeConfig.accentText}`}>
                              {shownSymbol}
                            </span>
                            <span className="text-4xl sm:text-5xl lg:text-6xl font-black text-white tracking-tight font-mono">
                              {displayBestPrice > 0 ? displayBestPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "0.00"}
                            </span>
                          </div>
                          {bestShown.converted && bestListing?.native_currency && bestListing.native_currency !== currency && bestListing.native_price ? (
                            <span className="text-xs text-zinc-400 font-mono mt-0.5">
                              {bestListing.native_currency} {bestListing.native_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                          ) : null}
                        </div>

                        {displayBestMrp > displayBestPrice && (<div className="flex flex-col">
                          <div className="flex items-baseline gap-1.5">
                            <span className="text-xs font-semibold text-zinc-500 uppercase tracking-wide">MRP:</span>
                            <span
                              className={`text-lg sm:text-xl font-bold font-mono ${
                                displayBestMrp > displayBestPrice
                                  ? "text-zinc-500 line-through"
                                  : "text-zinc-300"
                              }`}
                            >
                              {shownSymbol}
                              {displayBestMrp.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                          </div>
                          {bestShown.converted && bestListing?.native_currency && bestListing.native_currency !== currency && (bestListing.native_original_price || bestListing.native_price) ? (
                            <span className="text-xs text-zinc-500 font-mono mt-0.5">
                              {bestListing.native_currency} {(bestListing.native_original_price ?? bestListing.native_price ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                          ) : null}
                        </div>)}
                      </>
                    )}
                  </div>
                );
              })()}

              <div className="mt-2 text-xs font-medium text-zinc-400 flex flex-wrap items-center gap-2">
                <span>
                  Retailer: <strong className="text-white font-semibold">{bestListing.store_name}</strong>{conditionLabel(bestListing) ? <span className="ml-2 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 border border-amber-500/40">{conditionLabel(bestListing)}</span> : null}
                </span>
                {confidenceLabel && (
                  <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                    • <ShieldCheck className="w-3 h-3" /> {confidenceLabel}
                  </span>
                )}
                <span className="text-zinc-400" title="Rating and review count as the store's page states them">{reviewsLine(bestListing.rating, bestListing.review_count)}</span>
                {bestListing.native_currency !== currency && bestListing.native_price && (
                  <span className="text-zinc-500 font-mono">
                    (Native: {bestListing.native_currency} {bestListing.native_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })})
                  </span>
                )}
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <ProvenanceBadge
                  dataSource={bestListing.data_source}
                  scrapeLayer={bestListing.scrape_layer_used}
                />
                <button
                  type="button"
                  aria-label={inWishlist ? "Remove from wishlist" : "Add to wishlist"}
                  disabled={wishlistLoading}
                  onClick={handleToggleWishlist}
                  className={`apple-button apple-glass-pill inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium transition-all ${
                    inWishlist
                      ? "text-rose-400 bg-rose-500/10 border border-rose-500/30"
                      : "text-zinc-300 hover:text-rose-400 hover:bg-rose-500/10 border border-white/10"
                  }`}
                >
                  <Heart className={`w-3.5 h-3.5 ${inWishlist ? "fill-rose-500 text-rose-500" : ""}`} />
                  <span>{inWishlist ? "In Wishlist" : "Wishlist"}</span>
                </button>
                <button
                  type="button"
                  aria-label="Add product to a project bundle"
                  onClick={() => setIsAddToGroupOpen(true)}
                  className="apple-button apple-glass-pill inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10 border border-emerald-500/30"
                >
                  <FolderPlus className="w-3.5 h-3.5" />
                  <span>Add to Bundle</span>
                </button>
                <button
                  type="button"
                  aria-label="Inspect data provenance and scraping telemetry"
                  onClick={() => onInspectListing(bestListing)}
                  className="apple-button apple-glass-pill inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium text-zinc-200 hover:text-white"
                >
                  <Info className="w-3.5 h-3.5 text-cyan-400" />
                  <span>Inspect Provenance</span>
                </button>

                {isOutOfStock ? (
                  <a
                    href={cleanStoreUrl(bestListing.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    referrerPolicy="no-referrer"
                    aria-label={`View listing at ${bestListing.store_name} (Out of Stock)`}
                    className="apple-button inline-flex items-center gap-1.5 px-5 py-2 rounded-full text-xs font-semibold bg-zinc-800 hover:bg-zinc-700 text-zinc-300 hover:text-white border border-zinc-700 shadow-md transition-all ml-auto"
                  >
                    <span>Check Store (Out of Stock)</span>
                    <ExternalLink className="w-3.5 h-3.5 stroke-[2]" />
                  </a>
                ) : (
                  <a
                    href={cleanStoreUrl(bestListing.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    referrerPolicy="no-referrer"
                    aria-label={`Buy product directly at ${bestListing.store_name}`}
                    className={`apple-button inline-flex items-center gap-1.5 px-5 py-2 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg transition-all ml-auto`}
                  >
                    <span>Buy at {bestListing.store_name}</span>
                    <ExternalLink className="w-3.5 h-3.5 stroke-[2.5]" />
                  </a>
                )}
              </div>
            </motion.div>
          ) : null}
        </div>
      </div>

      <AddToGroupModal
        isOpen={isAddToGroupOpen}
        onClose={() => setIsAddToGroupOpen(false)}
        product={{
          id: product.id,
          title: product.title,
          price: bestListing?.converted_price ?? product.listings?.[0]?.converted_price ?? undefined,
          image_url: product.image_url,
        }}
      />

      <ImageZoomModal
        isOpen={isZoomOpen}
        onClose={() => setIsZoomOpen(false)}
        images={images}
        initialIndex={activeImageIndex}
        productTitle={product.title}
        category={product.category}
      />
    </div>
  );
}
