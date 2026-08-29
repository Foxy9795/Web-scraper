"use client";

import React from "react";
import { motion } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import {
  Store as StoreIcon,
  Zap,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  Info,
  ExternalLink,
  ShoppingBag,
  Clock,
} from "lucide-react";

interface StorePricingMatrixProps {
  sortedListings: StoreListing[];
  product: ProductDetail;
  currency: string;
  currencySymbol: string;
  themeConfig: any;
  animationStyle: string;
  springTransition: any;
  isDiscovering: boolean;
  discoveryStatus: string | null;
  onAutoDiscover: () => void;
  onSelectListing: (listing: StoreListing) => void;
}

export function StorePricingMatrix({
  sortedListings,
  product,
  currency,
  currencySymbol,
  themeConfig,
  animationStyle,
  springTransition,
  isDiscovering,
  discoveryStatus,
  onAutoDiscover,
  onSelectListing,
}: StorePricingMatrixProps) {
  return (
    <div className="mb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <StoreIcon className={`w-5 h-5 ${themeConfig.accentText}`} />
            <span>Store Pricing Matrix ({sortedListings.length} Retailers)</span>
          </h2>
          <p className="text-xs text-zinc-400 mt-0.5">
            Click any retailer card or image below to inspect full data source provenance & tracking telemetry.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <motion.button
            type="button"
            aria-label="Auto-discover prices across competitor stores"
            whileHover={animationStyle === "reduced" ? {} : { scale: 1.04 }}
            whileTap={animationStyle === "reduced" ? {} : { scale: 0.96 }}
            transition={springTransition}
            onClick={onAutoDiscover}
            disabled={isDiscovering}
            className={`apple-button apple-glass-pill flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold ${themeConfig.accentText} hover:text-white border ${themeConfig.accentBorder} shadow-sm`}
          >
            <Zap
              className={`w-3.5 h-3.5 ${
                isDiscovering ? "animate-spin text-amber-400" : themeConfig.accentText
              }`}
            />
            <span>{isDiscovering ? "Scanning Competitors..." : "Auto-Discover Across Stores"}</span>
          </motion.button>
        </div>
      </div>

      {discoveryStatus && (
        <div
          className={`apple-glass rounded-2xl p-3 px-4 mb-4 text-xs font-medium border ${themeConfig.accentBorder} ${themeConfig.accentText} flex items-center gap-2 animate-fadeIn`}
        >
          <Sparkles className="w-4 h-4 flex-shrink-0" />
          <span>{discoveryStatus}</span>
        </div>
      )}

      {/* Detailed Pricing & Provenance Table */}
      <div className="apple-glass rounded-3xl overflow-hidden border border-white/10 shadow-2xl mb-8">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-white/[0.02] text-[11px] font-semibold uppercase tracking-wider text-zinc-400 border-b border-white/5">
                <th className="py-4 px-6">Retailer</th>
                <th className="py-4 px-6">Price</th>
                <th className="py-4 px-6">MRP / List Price</th>
                <th className="py-4 px-6">Discount %</th>
                <th className="py-4 px-6">Stock</th>
                <th className="py-4 px-6">Data Provenance</th>
                <th className="py-4 px-6 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5 text-xs">
              {sortedListings.map((listing, idx) => (
                <tr
                  key={listing.id}
                  onClick={() => onSelectListing(listing)}
                  className={`hover:bg-white/[0.04] cursor-pointer transition-colors ${
                    idx === 0 ? "bg-emerald-950/15" : ""
                  }`}
                >
                  <td className="py-4 px-6 font-medium text-white flex items-center gap-2.5">
                    {idx === 0 && (
                      <span
                        className={`w-2 h-2 rounded-full ${themeConfig.pillActiveBg} shadow-sm`}
                        title="Best Price"
                      />
                    )}
                    <div>
                      <div className="font-semibold text-white">{listing.store_name}</div>
                      <div className="text-[10px] text-zinc-400 font-mono">{listing.store_domain}</div>
                    </div>
                  </td>

                  <td className={`py-4 px-6 font-bold ${themeConfig.accentText} font-mono text-sm`}>
                    {listing.converted_price
                      ? `${currencySymbol}${listing.converted_price.toFixed(2)}`
                      : "Unavailable"}
                    {listing.native_currency !== currency && listing.native_price && (
                      <div className="text-[10px] text-zinc-500 font-normal">
                        {listing.native_currency} {listing.native_price.toFixed(2)}
                      </div>
                    )}
                  </td>

                  <td className="py-4 px-6 text-zinc-300 font-mono">
                    {listing.converted_original_price &&
                    listing.converted_original_price > (listing.converted_price || 0) ? (
                      <div>
                        <span className="line-through text-zinc-500">
                          {currencySymbol}
                          {listing.converted_original_price.toFixed(2)}
                        </span>
                        {listing.native_currency !== currency && listing.native_original_price && (
                          <div className="text-[10px] text-zinc-600 line-through">
                            {listing.native_currency} {listing.native_original_price.toFixed(2)}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div>
                        <span className="text-zinc-300">
                          {currencySymbol}
                          {(listing.converted_original_price || listing.converted_price || 0).toFixed(2)}
                        </span>
                        {listing.native_currency !== currency && (
                          <div className="text-[10px] text-zinc-500">
                            {listing.native_currency} {(listing.native_original_price || listing.native_price || 0).toFixed(2)}
                          </div>
                        )}
                      </div>
                    )}
                  </td>

                  <td className="py-4 px-6">
                    {listing.discount_percent && listing.discount_percent > 0 ? (
                      <span className="inline-flex items-center gap-0.5 px-2.5 py-0.5 rounded-full text-[10px] font-black bg-rose-500/15 text-rose-400 border border-rose-500/30">
                        <span>-{Math.round(listing.discount_percent)}%</span>
                        <span className="text-[8px] opacity-75">OFF</span>
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-0.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-white/5 text-zinc-300 border border-white/10">
                        <span>0%</span>
                        <span className="text-[8px] text-zinc-400">OFF</span>
                      </span>
                    )}
                  </td>

                  <td className="py-4 px-6">
                    {listing.in_stock ? (
                      <span className={`inline-flex items-center gap-1 ${themeConfig.accentText} font-medium`}>
                        <CheckCircle2 className="w-3.5 h-3.5" /> In Stock
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-rose-400 font-semibold px-2 py-0.5 rounded-full bg-rose-500/15 border border-rose-500/30">
                        <AlertCircle className="w-3.5 h-3.5" /> Out of Stock
                      </span>
                    )}
                  </td>

                  <td className="py-4 px-6">
                    <ProvenanceBadge
                      dataSource={listing.data_source}
                      scrapeLayer={listing.scrape_layer_used}
                    />
                  </td>

                  <td className="py-4 px-6 text-right" onClick={(e) => e.stopPropagation()}>
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        aria-label={`Inspect data provenance for ${listing.store_name}`}
                        onClick={() => onSelectListing(listing)}
                        className="apple-button apple-glass-pill p-1.5 rounded-xl text-zinc-300 hover:text-white"
                        title="Inspect Data Provenance"
                      >
                        <Info className="w-3.5 h-3.5 text-cyan-400" />
                      </button>
                      <a
                        href={listing.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="apple-button apple-glass-pill inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium text-zinc-200 hover:text-white"
                      >
                        <span>Visit</span>
                        <ExternalLink className="w-3 h-3 text-zinc-400" />
                      </a>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Visual Bottom Store Cards: Click image or card to inspect provenance & telemetry */}
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
        {sortedListings.map((listing, idx) => (
          <motion.div
            key={listing.id}
            whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.01 }}
            transition={springTransition}
            onClick={() => onSelectListing(listing)}
            className={`apple-glass-card rounded-3xl p-5 border flex flex-col justify-between cursor-pointer group relative overflow-hidden transition-all ${
              idx === 0 ? "border-emerald-500/40 shadow-emerald-950/20" : "border-white/5"
            }`}
          >
            <div>
              {/* Retailer Thumbnail & Badge */}
              <div
                className="relative w-full h-36 rounded-2xl border border-white/5 overflow-hidden flex items-center justify-center mb-3 p-3 transition-transform duration-300 group-hover:scale-105"
                style={{ background: themeConfig.imageBackdropGradient }}
              >
                {product.image_url ? (
                  <img
                    src={getOptimizedImageUrl(product.image_url, true)}
                    alt={listing.store_name}
                    className="max-h-full max-w-full object-contain filter drop-shadow-lg"
                  />
                ) : (
                  <ShoppingBag className="w-8 h-8 text-zinc-600" />
                )}

                {listing.discount_percent && listing.discount_percent > 0 ? (
                  <div className="absolute top-2 left-2 z-10">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-500/25 text-rose-300 border border-rose-500/40 shadow-sm">
                      -{Math.round(listing.discount_percent)}% OFF
                    </span>
                  </div>
                ) : (
                  <div className="absolute top-2 left-2 z-10">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white/10 text-zinc-300 border border-white/15 shadow-sm">
                      0% OFF
                    </span>
                  </div>
                )}

                <div className="absolute bottom-2 right-2 z-10">
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-medium bg-black/80 text-cyan-300 border border-white/10 backdrop-blur-md">
                    <Info className="w-2.5 h-2.5" /> Click for Telemetry
                  </span>
                </div>
              </div>

              {/* Store Name & Domain */}
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="font-bold text-sm text-white group-hover:text-emerald-400 transition-colors">
                  {listing.store_name}
                </span>
                <span className="text-[10px] font-mono text-zinc-400 uppercase">{listing.store_domain}</span>
              </div>

              <div className="text-[11px] text-zinc-400 flex items-center gap-1 mb-3">
                <Clock className="w-3 h-3 text-zinc-500" />
                <span>Tracked live from {listing.store_name}</span>
              </div>
            </div>

            {/* Price Breakdown */}
            <div className="pt-3 border-t border-white/5 flex items-end justify-between">
              <div>
                {listing.converted_original_price &&
                listing.converted_original_price > (listing.converted_price || 0) ? (
                  <div className="text-[10px] text-zinc-500 line-through font-mono mb-0.5">
                    MRP {currencySymbol}
                    {listing.converted_original_price.toFixed(2)}
                  </div>
                ) : (
                  <div className="text-[10px] text-zinc-400 font-mono mb-0.5">
                    MRP {currencySymbol}
                    {(listing.converted_original_price || listing.converted_price || 0).toFixed(2)}
                  </div>
                )}

                <div className={`text-xl font-black ${themeConfig.accentText} tracking-tight`}>
                  {listing.converted_price
                    ? `${currencySymbol}${listing.converted_price.toFixed(2)}`
                    : "Unavailable"}
                </div>
              </div>

              <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                <a
                  href={listing.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="apple-button apple-glass-pill p-2 rounded-full text-zinc-300 hover:text-white"
                  title="Open in Retailer Store"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
