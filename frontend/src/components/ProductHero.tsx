"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { AddToGroupModal } from "@/components/AddToGroupModal";
import { Sparkles, Flame, Info, ExternalLink, Share2, Check, ShieldCheck, FolderPlus } from "lucide-react";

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
  const [copiedShare, setCopiedShare] = useState(false);
  const [isAddToGroupOpen, setIsAddToGroupOpen] = useState(false);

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

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 mb-10 pb-10 border-b border-white/5">
      {/* Image Showcase Column */}
      <motion.div
        whileHover={animationStyle === "reduced" ? {} : { scale: 1.01 }}
        transition={springTransition}
        className={`lg:col-span-5 apple-glass rounded-3xl p-8 border flex items-center justify-center relative overflow-hidden group shadow-2xl transition-all duration-500 ${themeConfig.imageBorderAccent}`}
        style={{
          background: isLightMode
            ? "radial-gradient(circle at 50% 60%, rgba(16, 185, 129, 0.12) 0%, rgba(241, 245, 249, 0.8) 50%, rgba(255, 255, 255, 0.98) 100%)"
            : themeConfig.imageBackdropGradient,
        }}
      >
        {/* Themed Ambient Spotlight */}
        <div
          className="absolute inset-0 pointer-events-none rounded-3xl opacity-70 group-hover:opacity-100 transition-opacity duration-500"
          style={{
            background: `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, transparent 65%)`,
          }}
        />

        {product.image_url ? (
          <img
            src={getOptimizedImageUrl(product.image_url, true)}
            alt={product.title}
            onError={(e) => {
              e.currentTarget.src = product.image_url || "";
            }}
            className="max-h-80 max-w-full object-contain filter drop-shadow-2xl group-hover:scale-105 transition-transform duration-500 ease-out relative z-10"
          />
        ) : (
          <div className="text-zinc-600 font-mono text-sm relative z-10">No Image Available</div>
        )}
      </motion.div>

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
          {bestListing && bestListing.converted_price != null ? (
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
                <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                  <Sparkles className={`w-3.5 h-3.5 ${themeConfig.accentText}`} />
                  <span>Lowest Tracked Price</span>
                </div>

                <div className="flex items-center gap-2">
                  {isAllTimeLow ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-black bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm">
                      <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
                      <span>All-Time Low</span>
                    </span>
                  ) : isLowest90d ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-500/20 text-sky-300 border border-sky-500/40">
                      90-Day Low
                    </span>
                  ) : null}

                  {bestListing.discount_percent && bestListing.discount_percent > 0 ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-black bg-rose-500/20 text-rose-300 border border-rose-500/40 shadow-sm animate-pulse">
                      <Flame className="w-3.5 h-3.5 text-rose-400" />
                      <span>-{Math.round(bestListing.discount_percent)}% OFF</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-white/5 text-zinc-400 border border-white/10">
                      Live Verified
                    </span>
                  )}
                </div>
              </div>

              {/* Massive Bold Price Display with Clean Layout */}
              <div className="flex flex-wrap items-baseline gap-4 mt-2">
                <div className="flex items-baseline gap-1">
                  <span className={`text-2xl sm:text-3xl font-extrabold ${themeConfig.accentText}`}>
                    {currencySymbol}
                  </span>
                  <span className="text-4xl sm:text-5xl lg:text-6xl font-black text-white tracking-tight font-mono">
                    {bestListing.converted_price.toFixed(2)}
                  </span>
                </div>

                {bestListing.converted_original_price && bestListing.converted_original_price > bestListing.converted_price ? (
                  <div className="flex items-baseline gap-1.5">
                    <span className="text-xs font-semibold text-zinc-500 uppercase tracking-wide">MRP:</span>
                    <span className="text-lg sm:text-xl font-bold text-zinc-500 line-through font-mono">
                      {currencySymbol}
                      {bestListing.converted_original_price.toFixed(2)}
                    </span>
                  </div>
                ) : (
                  <div className="flex items-baseline gap-1.5">
                    <span className="text-xs font-medium text-zinc-500 uppercase tracking-wide">MRP:</span>
                    <span className="text-lg sm:text-xl font-medium text-zinc-400 font-mono">
                      {currencySymbol}
                      {(bestListing.converted_original_price ?? bestListing.converted_price ?? 0).toFixed(2)}
                    </span>
                  </div>
                )}
              </div>

              <div className="mt-2 text-xs font-medium text-zinc-400 flex flex-wrap items-center gap-2">
                <span>
                  Retailer: <strong className="text-white font-semibold">{bestListing.store_name}</strong>
                </span>
                {confidenceLabel && (
                  <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                    • <ShieldCheck className="w-3 h-3" /> {confidenceLabel}
                  </span>
                )}
                {bestListing.native_currency !== currency && bestListing.native_price && (
                  <span className="text-zinc-500 font-mono">
                    (Native: {bestListing.native_currency} {bestListing.native_price.toFixed(2)})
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
                <a
                  href={bestListing.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`Buy product directly at ${bestListing.store_name}`}
                  className={`apple-button inline-flex items-center gap-1.5 px-5 py-2 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg transition-all ml-auto`}
                >
                  <span>Buy at {bestListing.store_name}</span>
                  <ExternalLink className="w-3.5 h-3.5 stroke-[2.5]" />
                </a>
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
          price: bestListing?.converted_price ?? product.listings?.[0]?.converted_price,
          image_url: product.image_url,
        }}
      />
    </div>
  );
}
