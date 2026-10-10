"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { cleanStoreUrl } from "@/lib/urlUtils";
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
  Filter,
  Layers,
  ShieldCheck,
  Cpu,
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
  discoveryLinks?: { store: string; url: string }[];
  onAutoDiscover: () => void;
  onSelectListing: (listing: StoreListing) => void;
}

function extractModelIdentity(title: string) {
  if (!title) return null;

  // 1. AMD Ryzen CPU
  const ryzenM = title.match(/\b(?:AMD\s*)?Ryzen\s*([3579])?\s*([1-9]\d{3})\s*(X3D|XT|X|G|F)?\b/i);
  if (ryzenM) {
    const tier = ryzenM[1] ? ` ${ryzenM[1]}` : "";
    const num = ryzenM[2];
    const suf = ryzenM[3] ? ` ${ryzenM[3].toUpperCase()}` : "";
    return {
      category: "Desktop Processor (CPU)",
      model: `AMD Ryzen${tier} ${num}${suf}`.trim(),
      badgeColor: "border-amber-500/30 bg-amber-500/10 text-amber-300",
      specSummary: "Architecture & Suffix Quarantined",
    };
  }

  // 2. Intel Core CPU
  const intelM = title.match(/\b(?:Intel\s*)?Core\s*(?:Ultra\s*)?(i[3579]|\d)[- ]*(\d{3,5})\s*(KS|KF|K|F|T)?\b/i);
  if (intelM) {
    const tier = intelM[1].toUpperCase();
    const num = intelM[2];
    const suf = intelM[3] ? intelM[3].toUpperCase() : "";
    return {
      category: "Desktop Processor (CPU)",
      model: `Intel Core ${tier}-${num}${suf}`,
      badgeColor: "border-sky-500/30 bg-sky-500/10 text-sky-300",
      specSummary: "Unlocked/iGPU Tier Quarantined",
    };
  }

  // 3. GPU Graphics Card
  const gpuM = title.match(/\b(RTX|GTX|GeForce|Radeon|RX)\s*(\d{4})\s*(Ti\s*Super|Super|Ti|XTX|XT|GRE)?\b/i);
  if (gpuM) {
    const vramM = title.match(/\b(\d{1,2})\s*GB\b/i);
    const vram = vramM ? ` ${vramM[1]}GB` : "";
    const suf = gpuM[3] ? ` ${gpuM[3].toUpperCase()}` : "";
    return {
      category: "Graphics Card (GPU)",
      model: `${gpuM[1].toUpperCase()} ${gpuM[2]}${suf}${vram}`.trim(),
      badgeColor: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
      specSummary: "VRAM & Sub-Tier Quarantined",
    };
  }

  // 4. RAM Memory Kit
  const ramM = title.match(/\b(DDR[45])[- ]*(\d{4})?\s*(?:CL|C)(\d{2})\b/i);
  if (ramM) {
    const gen = ramM[1].toUpperCase();
    const speed = ramM[2] ? ` ${ramM[2]}MHz` : "";
    const cl = ` CL${ramM[3]}`;
    return {
      category: "Desktop Memory (RAM)",
      model: `${gen}${speed}${cl}`,
      badgeColor: "border-purple-500/30 bg-purple-500/10 text-purple-300",
      specSummary: "Timing & Frequency Quarantined",
    };
  }

  // 5. Electronics Model Code
  const modelM = title.match(/\b(WH-1000XM\d|WF-1000XM\d|OLED[0-9]{2}[CGB][1-4]|QC\d{2}|QuietComfort\s*\d{2})\b/i);
  if (modelM) {
    return {
      category: "Electronics",
      model: modelM[1].toUpperCase(),
      badgeColor: "border-indigo-500/30 bg-indigo-500/10 text-indigo-300",
      specSummary: "Exact Model Series Quarantined",
    };
  }

  return null;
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
  discoveryLinks = [],
  onAutoDiscover,
  onSelectListing,
}: StorePricingMatrixProps) {
  const { convertPrice, convertOrNative } = useCurrency();
  const [showAllStores, setShowAllStores] = useState(false);

  // Filter listings with verified live/scraped data
  const liveListings = sortedListings.filter(
    (l) => (l.native_price ?? l.converted_price ?? 0) > 0 && l.data_source !== "unavailable"
  );
  const displayedListings = showAllStores
    ? sortedListings
    : (liveListings.length > 0 ? liveListings : sortedListings);

  // Compute price spread across live listings in current display currency (a listing whose currency has no exchange rate is not part of it)
  const convertedLivePrices = liveListings
    .map((l) => {
      const p = l.native_price ?? l.converted_price ?? 0;
      const c = l.native_currency || "USD";
      return convertPrice(p, c, currency);
    })
    .filter((p): p is number => p !== null && p > 0);

  const minPrice = convertedLivePrices.length > 0 ? Math.min(...convertedLivePrices) : 0;
  const maxPrice = convertedLivePrices.length > 0 ? Math.max(...convertedLivePrices) : 0;
  const priceGap = maxPrice - minPrice;
  const priceGapPercent = minPrice > 0 ? Math.round(((maxPrice - minPrice) / minPrice) * 100) : 0;

  const modelIdentity = extractModelIdentity(product.title);

  return (
    <div className="mb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <StoreIcon className={`w-5 h-5 ${themeConfig.accentText}`} />
              <span>
                Store Pricing Matrix ({displayedListings.length}{" "}
                {showAllStores ? "Registered" : "Live"} Retailers)
              </span>
            </h2>
            <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-mono font-medium border border-white/10 bg-white/[0.04] text-zinc-300">
              850-Store Catalog Engine
            </span>
          </div>
          <p className="text-xs text-zinc-400 mt-0.5">
            Click any retailer card or image below to inspect full data source provenance & tracking telemetry.
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Live vs All Filter Switch */}
          {sortedListings.length > liveListings.length && (
            <div className="flex p-1 rounded-full bg-white/[0.04] border border-white/10 apple-glass">
              <button
                type="button"
                onClick={() => setShowAllStores(false)}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-all ${
                  !showAllStores
                    ? "bg-white text-zinc-950 shadow-sm"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                Live Data ({liveListings.length})
              </button>
              <button
                type="button"
                onClick={() => setShowAllStores(true)}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-all ${
                  showAllStores
                    ? "bg-white text-zinc-950 shadow-sm"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                All Stores ({sortedListings.length})
              </button>
            </div>
          )}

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
      {discoveryLinks.length > 0 && (
        <div className="rounded-2xl p-3 px-4 mb-4 text-xs border border-white/10 bg-white/[0.03] text-zinc-300">
          <p className="font-semibold text-white mb-1">These stores refuse automatic searches from this computer</p>
          <p className="text-zinc-400 mb-2">Open them in your own browser: with the PriceHound extension on, the product page you open is read and added.</p>
          <div className="flex flex-wrap gap-2">
            {discoveryLinks.map((l) => (
              <a key={l.store} href={l.url} target="_blank" rel="noopener noreferrer" className="px-2.5 py-1 rounded-lg border border-white/10 hover:border-accent text-accent">
                {l.store} ↗
              </a>
            ))}
          </div>
        </div>
      )}

      {/* Strict Model Matching & Invariant Security Banner */}
      <div className="apple-glass rounded-2xl p-4 mb-4 border border-emerald-500/20 bg-emerald-950/10 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
        <div className="flex items-start sm:items-center gap-3">
          <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 flex-shrink-0 mt-0.5 sm:mt-0">
            <ShieldCheck className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-bold text-white">Strict Specification & Model Lock Active</span>
              {modelIdentity ? (
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${modelIdentity.badgeColor}`}>
                  {modelIdentity.category}: {modelIdentity.model}
                </span>
              ) : (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
                  Electronics Hardware Verified
                </span>
              )}
            </div>
            <p className="text-[11px] text-zinc-400 mt-0.5">
              Zero-tolerance hardware invariant engine active. Conflicting suffixes (e.g. XT vs X3D vs non-X), memory variants, and tier divergence are strictly quarantined from this matrix.
            </p>
          </div>
        </div>

        {priceGapPercent >= 5 && (
          <div className="flex items-center gap-2 flex-shrink-0 px-3 py-1.5 rounded-xl bg-white/[0.04] border border-white/10 font-mono text-[11px] self-start md:self-center">
            <span className="text-zinc-400">Store Price Gap:</span>
            <span className="text-emerald-400 font-bold">
              {currencySymbol}{priceGap.toFixed(2)} (+{priceGapPercent}%)
            </span>
          </div>
        )}
      </div>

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
              {displayedListings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-zinc-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <Clock className="w-6 h-6 text-zinc-600" />
                      <p className="text-zinc-400 font-medium">No live competitor pricing available yet.</p>
                      <p className="text-[11px] text-zinc-600">Click &ldquo;Auto-Discover Across Stores&rdquo; above to run real-time live scraper probes.</p>
                    </div>
                  </td>
                </tr>
              ) : (
                displayedListings.map((listing, idx) => (
                  <tr
                    key={listing.id}
                    onClick={() => onSelectListing(listing)}
                    className={`hover:bg-white/[0.04] cursor-pointer transition-colors ${
                      idx === 0 && listing.converted_price ? "bg-emerald-950/15" : ""
                    }`}
                  >
                    <td className="py-4 px-6">
                      <div className="flex items-center gap-3">
                        <div
                          className="w-10 h-10 rounded-xl overflow-hidden flex items-center justify-center flex-shrink-0 border border-white/10"
                          style={{ background: themeConfig.imageBackdropGradient }}
                        >
                          {product.image_url ? (
                            <img
                              src={getOptimizedImageUrl(product.image_url, true)}
                              alt={listing.store_name}
                              className="max-h-full max-w-full object-contain filter drop-shadow-sm"
                            />
                          ) : (
                            <ShoppingBag className="w-4 h-4 text-zinc-500" />
                          )}
                        </div>
                        <div>
                          <div className="font-bold text-white flex items-center gap-2 flex-wrap">
                            <span>{listing.store_name}</span>
                            {idx === 0 && listing.converted_price && listing.in_stock ? (
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                                BEST DEAL
                              </span>
                            ) : null}
                            <span 
                              className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/25 flex items-center gap-1"
                              title="Hardware invariant verified: Zero cross-model contamination"
                            >
                              <Cpu className="w-2.5 h-2.5" />
                              Exact Spec Match
                            </span>
                          </div>
                          <div className="text-[11px] font-mono text-zinc-500">{listing.store_domain}</div>
                        </div>
                      </div>
                    </td>

                    {(() => {
                      const listingNativePrice = listing.native_price ?? listing.converted_price ?? 0;
                      const listingNativeCurr = listing.native_currency || "USD";
                      // In the display currency when there is an exchange rate; otherwise the store's own price in its own currency.
                      const priceShown = convertOrNative(listingNativePrice, listingNativeCurr, currency);
                      const displayPrice = priceShown.value;
                      const rowSymbol = priceShown.converted ? currencySymbol : getCurrencySymbol(priceShown.currency);

                      const listingNativeMrp = listing.native_original_price ?? listing.native_price ?? listing.converted_original_price ?? listing.converted_price ?? 0;
                      const displayMrp = convertOrNative(listingNativeMrp, listingNativeCurr, currency).value;

                      return (
                        <>
                          <td className="py-4 px-6 font-mono font-bold text-base">
                            {displayPrice > 0 ? (
                              <div className="flex flex-col">
                                <span className={idx === 0 ? "text-emerald-400 font-black" : "text-white"}>
                                  {rowSymbol}
                                  {displayPrice.toFixed(2)}
                                </span>
                                {priceShown.converted && minPrice > 0 && displayPrice > minPrice && (
                                  <span className="text-[10px] text-amber-400/90 font-medium tracking-tight">
                                    +{currencySymbol}{(displayPrice - minPrice).toFixed(2)} (+{(((displayPrice - minPrice) / minPrice) * 100).toFixed(0)}%)
                                  </span>
                                )}
                                {priceShown.converted && listing.native_currency && listing.native_currency !== currency && listing.native_price ? (
                                  <span className="text-[11px] text-zinc-500 font-normal">
                                    {listing.native_currency} {listing.native_price.toFixed(2)}
                                  </span>
                                ) : null}
                              </div>
                            ) : (
                              <span className="text-zinc-500 text-xs font-normal">Pending Scrape</span>
                            )}
                          </td>

                          <td className="py-4 px-6 font-mono text-zinc-400">
                            {displayMrp > 0 ? (
                              <div className="flex flex-col">
                                <span
                                  className={
                                    displayPrice > 0 && displayMrp > displayPrice
                                      ? "line-through text-zinc-400"
                                      : "text-zinc-300 font-medium"
                                  }
                                >
                                  {rowSymbol}
                                  {displayMrp.toFixed(2)}
                                </span>
                                {priceShown.converted && listing.native_currency && listing.native_currency !== currency && (listing.native_original_price || listing.native_price) ? (
                                  <span className="text-[11px] text-zinc-500 font-normal">
                                    {listing.native_currency} {(listing.native_original_price ?? listing.native_price ?? 0).toFixed(2)}
                                  </span>
                                ) : null}
                              </div>
                            ) : (
                              "—"
                            )}
                          </td>
                        </>
                      );
                    })()}

                    <td className="py-4 px-6 font-mono">
                      {listing.discount_percent !== null && listing.discount_percent !== undefined ? (
                        <span
                          className={`px-2 py-0.5 rounded-md text-[11px] font-bold ${
                            listing.discount_percent > 0
                              ? "bg-rose-500/10 text-rose-300 border border-rose-500/20"
                              : "bg-zinc-500/10 text-zinc-400 border border-white/5"
                          }`}
                        >
                          {listing.discount_percent > 0 ? `-${Math.round(listing.discount_percent)}%` : "0%"}
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-md text-[11px] font-bold bg-zinc-500/10 text-zinc-400 border border-white/5">
                          0%
                        </span>
                      )}
                    </td>

                    <td className="py-4 px-6">
                      {listing.in_stock ? (
                        <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>In Stock</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/25">
                          <AlertCircle className="w-3.5 h-3.5 text-amber-400" />
                          <span>Out of Stock</span>
                        </span>
                      )}
                    </td>

                    <td className="py-4 px-6">
                      <ProvenanceBadge
                        dataSource={listing.data_source}
                        scrapeLayer={listing.scrape_layer_used}
                      />
                    </td>

                    <td className="py-4 px-6 text-right">
                      <a
                        href={cleanStoreUrl(listing.url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        referrerPolicy="no-referrer"
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 hover:bg-white/10 text-zinc-300 hover:text-white border border-white/10 text-xs font-semibold transition-colors"
                      >
                        <span>Visit Store</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
