"use client";

import { popProps } from "@/lib/originRect";
import { nativeLabel } from "@/lib/nativeLabel";
import React, { useState, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  X,
  ExternalLink,
  ShieldCheck,
  TrendingDown,
  Star,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  Sparkles,
  ShoppingBag,
  Bell,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { ProductDetail, fetchProductDetail, getOptimizedImageUrl } from "@/lib/api";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { ProductImage } from "./ProductImage";
import { StoreLogo } from "./StoreLogo";
import { SetAlertModal } from "./SetAlertModal";
import { PriceChart } from "@/components/pricehound/PriceChart";

interface ProductQuickViewModalProps {
  productId: number | null;
  onClose: () => void;
}

export const ProductQuickViewModal: React.FC<ProductQuickViewModalProps> = ({
  productId,
  onClose,
}) => {
  const { themeConfig, animationStyle, imageStagingStyle, playClickSound } = useSettings();
  const isWhiteStaging = imageStagingStyle === "scraped-white";
  const { currency, currencySymbol } = useCurrency();

  const [detail, setDetail] = useState<ProductDetail | null>(null);
  // The line is the recorded readings of the cheapest store that can be bought from now (values are already in the display currency).
  const quickPoints = React.useMemo(() => {
    const d = detail;
    if (!d || !d.listings?.length) return { points: [] as { t: number; v: number }[], store: undefined as string | undefined };
    const buyable = d.listings.filter((l) => l.in_stock !== false && l.converted_price != null && l.converted_price > 0);
    const best = (buyable.length ? buyable : d.listings.filter((l) => l.converted_price != null)).sort((x, y) => (x.converted_price ?? 0) - (y.converted_price ?? 0))[0];
    if (!best) return { points: [], store: undefined };
    const pts = (d.price_history ?? [])
      .filter((h) => h.store_name === best.store_name && typeof h.converted_price === "number" && h.converted_price > 0)
      .map((h) => ({ t: Date.parse(h.recorded_at), v: h.converted_price as number }))
      .filter((p) => Number.isFinite(p.t))
      .sort((x, y) => x.t - y.t);
    return { points: pts, store: best.store_name };
  }, [detail]);
  const [isLoading, setIsLoading] = useState(false);
  const [isAlertOpen, setIsAlertOpen] = useState(false);
  const [activeImageIndex, setActiveImageIndex] = useState(0);

  useEffect(() => {
    if (productId) {
      setActiveImageIndex(0);
      setIsLoading(true);
      fetchProductDetail(productId, currency)
        .then((data) => setDetail(data))
        .catch((err) => console.error("Failed to fetch product quick view", err))
        .finally(() => setIsLoading(false));
    } else {
      setDetail(null);
    }
  }, [productId, currency]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    if (productId) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [productId, onClose]);

  useEffect(() => {
    if (productId) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [productId]);

  return (
    <AnimatePresence>
      {productId && (
        <motion.div
          key="quickview-modal-root"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.36, ease: [0.5, 0, 0.2, 1] } }}
          transition={{ duration: 0.25 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto"
          role="dialog"
          aria-modal="true"
        >
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.22, ease: [0.32, 0.72, 0, 1] } }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/75"
          />

        {/* Modal Window */}
        <motion.div
          role="dialog"
          aria-modal="true"
          aria-labelledby="quickview-title"
          initial={popProps().initial}
          animate={popProps().animate}
          exit={popProps().exit}
          style={{ willChange: "transform, opacity" }}
          className="relative w-full max-w-2xl bg-[var(--surface)] rounded-3xl p-6 sm:p-8 shadow-2xl border border-[var(--border)] overflow-hidden z-10 max-h-[90vh] flex flex-col"
        >
          {/* Header Close Bar */}
          <div className="flex items-center justify-between pb-4 border-b border-white/10 mb-5">
            <div className="flex items-center gap-2">
              <span className={`text-[11px] font-mono font-bold uppercase tracking-wider px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                Quick Glance
              </span>
              <span className="text-xs text-zinc-400 font-medium">
                Live Multi-Store Verification
              </span>
            </div>
            <button
              type="button"
              aria-label="Close product quick glance modal"
              onClick={() => {
                playClickSound();
                onClose();
              }}
              className="p-1.5 rounded-full text-zinc-400 hover:text-white hover:bg-white/10 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {isLoading ? (
            <div className="py-20 flex flex-col items-center justify-center gap-3 text-zinc-400">
              <div className="w-6 h-6 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
              <span className="text-xs font-mono">Fetching store telemetry...</span>
            </div>
          ) : detail ? (() => {
            const modalImages = detail.images && detail.images.length > 0 ? detail.images : (detail.image_url ? [detail.image_url] : []);
            const activeImageUrl = modalImages[activeImageIndex] || detail.image_url;
            const hasMultipleImages = modalImages.length > 1;

            return (
            <div className="flex-1 overflow-y-auto pr-1 space-y-6">
              {/* Product Top Strip */}
              <div className="flex flex-col sm:flex-row gap-5 items-start">
                <div
                  className={`w-28 h-28 sm:w-36 sm:h-36 rounded-2xl p-2 flex items-center justify-center flex-shrink-0 relative overflow-hidden group border transition-all ${
                    isWhiteStaging
                      ? "bg-white border-black/10 shadow-sm"
                      : imageStagingStyle === "none"
                      ? "bg-transparent border-transparent"
                      : "bg-[var(--surface-elevated)] border-[var(--border)]"
                  }`}
                  style={{
                    background: isWhiteStaging
                      ? "#ffffff"
                      : imageStagingStyle === "spotlight"
                      ? themeConfig.imageBackdropGradient
                      : undefined,
                  }}
                >
                  <ProductImage
                    key={activeImageUrl}
                    src={activeImageUrl}
                    alt={`${detail.title} - view ${activeImageIndex + 1}`}
                    category={detail.category}
                    transparent={false}
                    className="w-full h-full object-contain"
                  />

                  {hasMultipleImages && (
                    <>
                      <button
                        type="button"
                        aria-label="Previous product image"
                        onClick={(e) => {
                          e.stopPropagation();
                          playClickSound();
                          setActiveImageIndex((prev) => (prev > 0 ? prev - 1 : modalImages.length - 1));
                        }}
                        className="absolute left-1 top-1/2 -translate-y-1/2 z-20 w-6 h-6 rounded-full bg-black/70 hover:bg-black/90 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all duration-200 hover:scale-110 shadow-md"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Next product image"
                        onClick={(e) => {
                          e.stopPropagation();
                          playClickSound();
                          setActiveImageIndex((prev) => (prev < modalImages.length - 1 ? prev + 1 : 0));
                        }}
                        className="absolute right-1 top-1/2 -translate-y-1/2 z-20 w-6 h-6 rounded-full bg-black/70 hover:bg-black/90 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all duration-200 hover:scale-110 shadow-md"
                      >
                        <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                      <div className="absolute bottom-1 right-1 px-1.5 py-0.5 rounded-full bg-black/75 text-[11px] font-mono font-bold text-white/90 border border-white/10 shadow-sm">
                        {activeImageIndex + 1}/{modalImages.length}
                      </div>
                    </>
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1.5">
                    <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                      {detail.category}
                    </span>
                    {detail.brand && (
                      <>
                        <span className="text-zinc-600">•</span>
                        <span className="text-[11px] font-medium text-zinc-300">
                          {detail.brand}
                        </span>
                      </>
                    )}
                  </div>

                  <h3 id="quickview-title" className="text-base sm:text-lg font-bold text-white leading-snug mb-2 line-clamp-2">
                    {detail.title}
                  </h3>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => setIsAlertOpen(true)}
                      className="apple-button inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-white/10 text-white hover:bg-white/15 transition-colors"
                    >
                      <Bell className="w-3.5 h-3.5 text-amber-400" />
                      <span>Set Price Drop Alert</span>
                    </button>

                    <Link
                      href={`/products/${detail.id}`}
                      onClick={onClose}
                      className={`apple-button inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder} hover:brightness-110 transition-all`}
                    >
                      <span>Full Analysis & History</span>
                      <ArrowRight className="w-3 h-3 stroke-[2.5]" />
                    </Link>
                  </div>
                </div>
              </div>

              {/* Interactive Price Trajectory Graph */}
              <div className="pt-1">
                <PriceChart points={quickPoints.points} storeName={quickPoints.store} />
              </div>

              {/* Store Pricing Table */}
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-zinc-400">
                    Live Store Prices ({detail.listings?.length || 0} Retailers)
                  </h4>
                  <div className="flex items-center gap-1 text-[11px] text-emerald-400 font-medium">
                    <ShieldCheck className="w-3.5 h-3.5" />
                    <span>Verified Authenticity</span>
                  </div>
                </div>

                <div className="space-y-2">
                  {detail.listings && detail.listings.length > 0 ? (
                    detail.listings.map((l) => (
                      <div
                        key={l.id}
                        className="bg-[var(--surface-elevated)] rounded-2xl p-3.5 flex items-center justify-between gap-3 border border-[var(--border)] hover:border-[var(--border-hover)] transition-all"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <StoreLogo
                            domain={l.store_domain}
                            name={l.store_name}
                            className="w-8 h-8 rounded-xl object-contain bg-white/5 p-1"
                          />
                          <div className="min-w-0 flex flex-col">
                            <div className="flex items-center gap-1.5">
                              <span className="text-xs font-bold text-white truncate">
                                {l.store_name}
                              </span>
                              {l.in_stock ? (
                                <span className="text-[11px] font-mono text-emerald-400 bg-emerald-500/10 px-1 rounded">
                                  In Stock
                                </span>
                              ) : (
                                <span className="text-[11px] font-mono text-zinc-400 bg-white/5 px-1 rounded">
                                  Out of Stock
                                </span>
                              )}
                            </div>
                            <span className="text-[11px] text-zinc-400 font-mono">
                              {l.store_domain}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center gap-3 flex-shrink-0">
                          <div className="flex flex-col items-end">
                            <span className="text-sm sm:text-base font-extrabold text-white">
                              {l.converted_formatted || (
                                l.converted_price != null
                                  ? `${currencySymbol}${l.converted_price.toFixed(2)}`
                                  // no exchange rate to the display currency: the store's own price in its own currency
                                  : `${getCurrencySymbol(l.native_currency)}${(l.native_price ?? 0).toFixed(2)}`
                              )}
                            </span>
                            {l.converted_price != null && l.native_currency !== currency && (
                              <span className="text-[11px] text-zinc-400 font-mono">
                                ({nativeLabel(l.native_currency, (l.native_price ?? 0).toFixed(2))})
                              </span>
                            )}
                          </div>

                          <a
                            href={cleanStoreUrl(l.url)}
                            target="_blank"
                            rel="noopener noreferrer"
                            referrerPolicy="no-referrer"
                            className="p-2 rounded-xl bg-white/10 text-zinc-300 hover:text-white hover:bg-white/20 transition-all apple-button"
                            title={`Open store page on ${l.store_name}`}
                          >
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="p-6 text-center text-zinc-400 text-xs">
                      No store listings currently available for this item.
                    </div>
                  )}
                </div>
              </div>
            </div>
            );
          })() : null}
        </motion.div>

        {/* Price Alert Modal */}
        {detail && isAlertOpen && (
          <SetAlertModal
            isOpen={isAlertOpen}
            onClose={() => setIsAlertOpen(false)}
            productId={detail.id}
            productName={detail.title}
            currentPrice={detail.listings?.[0]?.converted_price || 0}
            currency={currency}
          />
        )}
        </motion.div>
      )}
    </AnimatePresence>
  );
};
