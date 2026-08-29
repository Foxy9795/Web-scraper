"use client";

import React from "react";
import Link from "next/link";
import { ProductItem, getOptimizedImageUrl } from "@/lib/api";
import { TrendingDown, Store, Flame, ArrowUpRight, Eye, FolderPlus } from "lucide-react";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { AddToGroupModal } from "@/components/AddToGroupModal";

interface ProductCardProps {
  product: ProductItem;
  currencySymbol: string;
  onQuickView?: (productId: number) => void;
}

const ProductCardComponent: React.FC<ProductCardProps> = ({
  product,
  currencySymbol,
  onQuickView,
}) => {
  const {
    themeConfig,
    cardDensity,
    imageStagingStyle,
    backgroundColor,
    playClickSound,
  } = useSettings();

  const [isAddToGroupOpen, setIsAddToGroupOpen] = React.useState(false);
  const isLightMode = isColorLight(backgroundColor);

  const getDealBadge = (rating: string) => {
    switch (rating) {
      case "STEAL":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-black bg-rose-500/25 text-rose-400 dark:text-rose-300 border border-rose-500/40 shadow-md">
            <Flame className="w-3 h-3 text-rose-500" /> STEAL
          </span>
        );
      case "GREAT_DEAL":
        return (
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold ${themeConfig.accentBg} ${themeConfig.accentText} ${themeConfig.accentBorder} shadow-md`}>
            <TrendingDown className="w-3 h-3" /> GREAT DEAL
          </span>
        );
      case "GOOD_PRICE":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-medium bg-cyan-500/25 text-cyan-400 dark:text-cyan-300 border border-cyan-500/40">
            GOOD PRICE
          </span>
        );
      default:
        return null;
    }
  };

  const isCompact = cardDensity === "compact";

  const getImageCanvasBackground = () => {
    if (isLightMode) {
      switch (imageStagingStyle) {
        case "spotlight":
          return "radial-gradient(circle at 50% 60%, rgba(16, 185, 129, 0.12) 0%, rgba(241, 245, 249, 0.75) 55%, rgba(255, 255, 255, 0.95) 100%)";
        case "pedestal":
          return "linear-gradient(180deg, rgba(255, 255, 255, 0.95) 0%, rgba(241, 245, 249, 0.95) 100%)";
        case "minimal":
          return "rgba(0, 0, 0, 0.025)";
        case "none":
          return "transparent";
        default:
          return "linear-gradient(180deg, rgba(255, 255, 255, 0.95) 0%, rgba(241, 245, 249, 0.95) 100%)";
      }
    }

    switch (imageStagingStyle) {
      case "spotlight":
      case "pedestal":
        return themeConfig.imageBackdropGradient;
      case "minimal":
        return "rgba(255, 255, 255, 0.02)";
      case "none":
        return "transparent";
      default:
        return themeConfig.imageBackdropGradient;
    }
  };

  return (
    <div className="h-full relative group">
      <Link
        href={`/products/${product.id}`}
        onClick={() => {
          playClickSound();
          if (typeof window !== "undefined") {
            sessionStorage.setItem("pricehound_catalog_scroll", String(window.scrollY));
          }
        }}
        className={`apple-glass-card rounded-3xl flex flex-col justify-between h-full group relative overflow-hidden block ${themeConfig.cardBorderHover} shadow-xl hover:shadow-2xl transition-all duration-300 ${
          isCompact ? "p-4 sm:p-5" : "p-6 sm:p-7"
        }`}
      >
        <div>
          {/* Theme-Adaptive Scraped Product Image Canvas */}
          <div
            className={`relative w-full rounded-2xl border overflow-hidden flex items-center justify-center transition-all duration-300 ${
              isCompact ? "h-48 sm:h-52 mb-4 p-4" : "h-64 sm:h-72 mb-5 p-6"
            } ${imageStagingStyle === "none" ? "border-transparent" : themeConfig.imageBorderAccent}`}
            style={{
              background: getImageCanvasBackground(),
            }}
          >
            {/* Ambient Halo Spotlight Glow */}
            {imageStagingStyle === "spotlight" && (
              <div
                className="absolute inset-0 pointer-events-none rounded-2xl opacity-60 group-hover:opacity-100 transition-opacity duration-300"
                style={{
                  background: `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, transparent 65%)`,
                }}
              />
            )}

            {product.image_url ? (
              <img
                src={getOptimizedImageUrl(product.image_url, true)}
                alt={product.title}
                onError={(e) => {
                  e.currentTarget.src = product.image_url || "";
                }}
                className="max-h-full max-w-full object-contain filter drop-shadow-2xl relative z-10 group-hover:scale-105 transition-transform duration-300 ease-out"
                loading="lazy"
                decoding="async"
              />
            ) : (
              <div className="text-zinc-600 text-sm font-mono relative z-10">No Image Available</div>
            )}

            {/* Deal & 90d Badges (Top Left) */}
            <div className="absolute top-3 left-3 flex flex-col gap-1.5 z-20">
              {getDealBadge(product.deal_rating)}
              {product.is_lowest_in_90_days && (
                <span className="relative flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-black bg-gradient-to-r from-emerald-500/30 to-teal-500/30 text-emerald-300 border border-emerald-400/50 shadow-md">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping mr-0.5" />
                  ALL-TIME LOW
                </span>
              )}
            </div>

            {/* Store Count Badge & Quick Glance & Add to Group Button (Top Right) */}
            <div className="absolute top-3 right-3 z-20 flex items-center gap-1.5">
              <button
                type="button"
                aria-label="Add to Project Bundle"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  playClickSound();
                  setIsAddToGroupOpen(true);
                }}
                title="Add to Project Bundle"
                className="p-1.5 rounded-full bg-black/70 hover:bg-emerald-500/20 text-zinc-300 hover:text-emerald-400 border border-white/10 hover:border-emerald-500/30 transition-all shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
              >
                <FolderPlus className="w-3.5 h-3.5" />
              </button>
              {onQuickView && (
                <button
                  type="button"
                  aria-label="Quick Glance across all stores"
                  onClick={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    playClickSound();
                    onQuickView(product.id);
                  }}
                  title="Quick Glance across all stores"
                  className="p-1.5 rounded-full bg-black/70 hover:bg-white/20 text-zinc-300 hover:text-white border border-white/10 transition-all shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
                >
                  <Eye className="w-3.5 h-3.5" />
                </button>
              )}
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[10px] font-medium bg-black/70 text-zinc-300 border border-white/10 shadow-sm">
                <Store className="w-3 h-3 text-zinc-400" />
                <span>{product.store_count} {product.store_count === 1 ? "store" : "stores"}</span>
              </span>
            </div>
          </div>

          {/* Brand & Category Info */}
          <div className="flex items-center gap-2 mb-1.5">
            <span className={`text-xs font-bold tracking-wider uppercase ${themeConfig.accentText}`}>
              {product.category || "General"}
            </span>
            {product.brand && (
              <>
                <span className="text-zinc-600 text-xs">•</span>
                <span className="text-xs font-medium text-zinc-400">
                  {product.brand}
                </span>
              </>
            )}
          </div>

          {/* Title */}
          <h3 className={`font-bold text-white line-clamp-2 mb-4 group-hover:text-white transition-colors leading-snug tracking-tight ${
            isCompact ? "text-sm sm:text-base" : "text-base sm:text-lg"
          }`}>
            {product.title}
          </h3>
        </div>

        {/* Pricing & Footer Bar */}
        <div className="pt-4 border-t border-white/5 flex items-end justify-between">
          <div>
            {product.original_price_converted && product.best_price && product.original_price_converted > product.best_price ? (
              <div className="flex items-center gap-1.5 mb-1">
                <span className="text-xs text-zinc-500 line-through font-mono">
                  MRP {currencySymbol}{product.original_price_converted.toFixed(2)}
                </span>
                <span className="text-[10px] font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
                  Save {currencySymbol}{(product.original_price_converted - product.best_price).toFixed(0)}
                </span>
              </div>
            ) : (
              <div className="text-xs text-zinc-400 font-mono mb-1">
                MRP {currencySymbol}{(product.original_price_converted || product.best_price || 0).toFixed(2)}
              </div>
            )}

            <div className={`font-black text-white tracking-tight flex items-baseline gap-1 ${
              isCompact ? "text-xl sm:text-2xl" : "text-2xl sm:text-3xl"
            }`}>
              {product.best_price !== undefined && product.best_price !== null ? (
                <>
                  <span className={themeConfig.accentText}>{currencySymbol}</span>
                  <span>{product.best_price.toFixed(2)}</span>
                </>
              ) : (
                <span className="text-sm text-zinc-500 font-normal">Unavailable</span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {product.discount_percent > 0 ? (
              <span className="text-xs font-black text-rose-400 bg-rose-500/15 px-2.5 py-1 rounded-full border border-rose-500/30 shadow-sm flex items-center gap-0.5">
                <span>-{Math.round(product.discount_percent)}%</span>
                <span className="text-[9px] font-normal opacity-80 uppercase">OFF</span>
              </span>
            ) : (
              <span className="text-[11px] font-semibold text-zinc-300 bg-white/5 px-2 py-0.5 rounded-full border border-white/10 flex items-center gap-0.5">
                <span>0%</span>
                <span className="text-[8px] font-normal opacity-70 uppercase">OFF</span>
              </span>
            )}
            <div className={`w-8 h-8 rounded-full bg-white/5 group-hover:${themeConfig.pillActiveBg} text-zinc-300 flex items-center justify-center transition-all shadow-sm`}>
              <ArrowUpRight className="w-4 h-4" />
            </div>
          </div>
        </div>
      </Link>

      <AddToGroupModal
        isOpen={isAddToGroupOpen}
        onClose={() => setIsAddToGroupOpen(false)}
        product={{
          id: product.id,
          title: product.title,
          price: product.best_price,
          image_url: product.image_url,
        }}
      />
    </div>
  );
};

export const ProductCard = React.memo(ProductCardComponent);

