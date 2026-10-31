"use client";

import { AnimatedPrice } from "@/components/AnimatedPrice";
import { nativeLabel } from "@/lib/nativeLabel";
import { askConfirm } from "@/components/ConfirmHost";
import { showAppleToast } from "@/components/AppleToast";
import { conditionLabel } from "@/lib/condition";
import { fmt2 } from "@/lib/format";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl, unlinkStoreListing } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { OpenStoreButton } from "@/components/OpenStoreButton";
import Stars from "@/components/Stars";
import { failureReason, isBestCandidate, isStale, lastReadLabel, needsOwnerBrowser, newestRead, retailerCount, sortFreshFirst } from "@/lib/listingStatus";
import {
  Store as StoreIcon,
  Zap,
  CheckCircle2,
  AlertCircle,
  Trash2,
  ShoppingBag,
  Clock,
  ShieldCheck,
  RefreshCw,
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
  jobPanel?: React.ReactNode;
  discoveryLinks?: { store: string; url: string }[];
  onAutoDiscover: () => void;
  onCancelDiscover?: () => void;
  onSelectListing: (listing: StoreListing) => void;
  onReload?: () => void;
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

function unavailableLabel(listing: { availability_detail?: string | null }): string {
  switch (listing.availability_detail) {
    case "coming_soon": return "Available soon";
    case "preorder": return "Pre-order";
    case "third_party_only": return "Not sold by this store";
    case "backorder": return "Back-order";
    default: return "Out of stock";
  }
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
  jobPanel,
  discoveryLinks = [],
  onAutoDiscover,
  onCancelDiscover,
  onSelectListing,
  onReload,
}: StorePricingMatrixProps) {
  const { convertPrice, convertOrNative } = useCurrency();
  const [showAllStores, setShowAllStores] = useState(false);
  // Rows the owner asked their own browser to read: listing id -> the read time it had (the row is "read" once that changes) and when it was asked.
  const [waiting, setWaiting] = useState<Record<number, { since: number; baseline: string | null }>>({});
  const [hint, setHint] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(t);
  }, []);

  // A row is part of the latest run only if it was read recently; stale and failed rows are listed after the current ones (price order is kept inside each group).
  const ordered = useMemo(() => sortFreshFirst(sortedListings, now), [sortedListings, now]);
  const newest = useMemo(() => newestRead(sortedListings), [sortedListings]);

  // Filter listings with verified live/scraped data
  const liveListings = ordered.filter(
    (l) => (l.native_price ?? l.converted_price ?? 0) > 0 && l.data_source !== "unavailable"
  );
  const displayedListings = showAllStores
    ? ordered
    : (liveListings.length > 0 ? liveListings : ordered);
  const unreadable = ordered.filter((l) => !displayedListings.includes(l));

  // After "Visit Store" asked the extension to read a page: reload the product every few seconds until that row has a newer read (or 3 minutes pass).
  const reloadRef = useRef(onReload);
  useEffect(() => {
    reloadRef.current = onReload;
  });
  const waitingIds = Object.keys(waiting);
  useEffect(() => {
    if (waitingIds.length === 0) return;
    const t = setInterval(() => reloadRef.current?.(), 5000);
    return () => clearInterval(t);
  }, [waitingIds.length]);
  useEffect(() => {
    if (waitingIds.length === 0) return;
    const done = waitingIds.filter((id) => {
      const w = waiting[Number(id)];
      const l = sortedListings.find((x) => x.id === Number(id));
      return !l || (l.last_scraped_at ?? null) !== w.baseline || Date.now() - w.since > 180_000;
    });
    if (done.length) {
      setWaiting((prev) => {
        const next = { ...prev };
        done.forEach((id) => delete next[Number(id)]);
        return next;
      });
    }
  }, [sortedListings, waiting, waitingIds]);

  const onStoreRequested = (listingId: number, extension: boolean) => {
    if (!extension) {
      setHint("The PriceHound browser extension did not answer, so the store page was only opened. Install or enable the extension to have this page read in your own browser.");
      return;
    }
    const l = sortedListings.find((x) => x.id === listingId);
    setHint(`Asked your PriceHound extension to read ${l?.store_name ?? "the store"} in the opened tab. This row updates by itself when it has.`);
    setWaiting((prev) => ({ ...prev, [listingId]: { since: Date.now(), baseline: l?.last_scraped_at ?? null } }));
    reloadRef.current?.();
  };

  // Compute price spread across live listings in current display currency (a listing whose currency has no exchange rate is not part of it)
  // A store that says the item is unavailable is not a price anyone can pay: it is left out unless no store can sell it.
  const inStockListings = liveListings.some((l) => l.in_stock !== false) ? liveListings.filter((l) => l.in_stock !== false) : liveListings;
  const newCopies = inStockListings.some((l) => !conditionLabel(l)) ? inStockListings.filter((l) => !conditionLabel(l)) : inStockListings;
  // A store whose own data disagrees on stock is not the reference price either: the "best" row, the +amount on the others and the spread all use the same set.
  const buyableListings = newCopies.some((l) => l.availability_detail !== "conflicting") ? newCopies.filter((l) => l.availability_detail !== "conflicting") : newCopies;
  // The best row is the cheapest NEW copy that can be bought: a used copy is shown, but never highlighted as the best.
  // the cheapest of the candidates (the table is ordered by freshness, so the first candidate is not necessarily the cheapest)
  const bestId = displayedListings
    .filter((l) => isBestCandidate(l, now, newest) && !conditionLabel(l))
    .map((l) => ({ id: l.id, p: convertPrice(l.native_price ?? l.converted_price ?? 0, l.native_currency || "USD", currency) }))
    .filter((x): x is { id: number; p: number } => x.p !== null && x.p > 0)
    .sort((a, b) => a.p - b.p)[0]?.id;
  const convertedLivePrices = buyableListings
    .map((l) => {
      const p = l.native_price ?? l.converted_price ?? 0;
      const c = l.native_currency || "USD";
      return convertPrice(p, c, currency);
    })
    .filter((p): p is number => p !== null && p > 0);

  // The reference price is the best-marked row's own price, so "+amount" on every other row is the gap to the row that says BEST DEAL.
  const bestRow = bestId !== undefined ? displayedListings.find((l) => l.id === bestId) : undefined;
  const bestRowPrice = bestRow ? convertPrice(bestRow.native_price ?? bestRow.converted_price ?? 0, bestRow.native_currency || "USD", currency) : null;
  const minPrice = bestRowPrice && bestRowPrice > 0 ? bestRowPrice : convertedLivePrices.length > 0 ? Math.min(...convertedLivePrices) : 0;
  const maxPrice = convertedLivePrices.length > 0 ? Math.max(...convertedLivePrices) : 0;
  const priceGap = maxPrice - minPrice;
  const priceGapPercent = minPrice > 0 ? Math.round(((maxPrice - minPrice) / minPrice) * 100) : 0;

  const modelIdentity = extractModelIdentity(product.title);

  return (
    <div className="mb-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <StoreIcon className={`w-5 h-5 ${themeConfig.accentText}`} />
              <span>
                Store Pricing Matrix ({retailerCount(displayedListings.length, showAllStores ? "Registered" : "Live")})
              </span>
            </h2>
          </div>
          <p className="text-xs text-zinc-400 mt-0.5">
            Click a store row to see where its price came from. Rows marked unverified are not counted as the lowest price.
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
            onClick={isDiscovering && onCancelDiscover ? onCancelDiscover : onAutoDiscover}
            disabled={isDiscovering && !onCancelDiscover}
            className={`apple-button apple-glass-pill flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold ${themeConfig.accentText} hover:text-white border ${themeConfig.accentBorder} shadow-sm`}
          >
            <Zap
              className={`w-3.5 h-3.5 ${
                isDiscovering ? "animate-spin text-amber-400" : themeConfig.accentText
              }`}
            />
            <span>{isDiscovering ? (onCancelDiscover ? "Stop searching" : "Searching other stores...") : "Find this product in other stores"}</span>
          </motion.button>
        </div>
      </div>

      {jobPanel}
      {hint && (
        <p role="status" aria-live="polite" className="rounded-xl px-3 py-2 mb-3 text-xs border border-white/10 bg-white/[0.04] text-zinc-300 flex items-start gap-2">
          <RefreshCw className="w-3.5 h-3.5 mt-0.5 shrink-0" aria-hidden="true" />
          <span className="flex-1">{hint}</span>
          <button type="button" aria-label="Dismiss this message" onClick={() => setHint(null)} className="min-h-10 min-w-10 -my-2 -mr-2 rounded-full text-zinc-400 hover:text-white">×</button>
        </p>
      )}
      {!showAllStores && unreadable.length > 0 && (
        <div className="rounded-xl px-3 py-2 mb-3 text-xs border border-amber-500/30 bg-amber-500/10 text-amber-400 flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="font-semibold">{unreadable.length} store{unreadable.length === 1 ? " has" : "s have"} no current price:</span>
          <span className="text-zinc-300">
            {unreadable.slice(0, 6).map((l) => `${l.store_name} (${(failureReason(l)?.label ?? "not read yet").toLowerCase()})`).join(", ")}
            {unreadable.length > 6 ? `, and ${unreadable.length - 6} more` : ""}
          </span>
          <button type="button" onClick={() => setShowAllStores(true)} className="underline font-semibold min-h-10 px-1">Show them</button>
        </div>
      )}
      {discoveryLinks.length > 0 && (
        <div className="rounded-2xl p-3 px-4 mb-4 text-xs border border-white/10 bg-white/[0.03] text-zinc-300">
          <p className="font-semibold text-white mb-1">These stores gave no result to the automatic search</p>
          <p className="text-zinc-400 mb-2">Some of them block automatic readers from this network, others may simply not stock this product. You can look it up there yourself and paste its link into Track Product.</p>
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
              <span className="font-bold text-white">Only the same model is compared</span>
              {modelIdentity ? (
                <span className={`px-2 py-0.5 rounded-full text-[11px] font-mono font-bold border ${modelIdentity.badgeColor}`}>
                  {modelIdentity.category}: {modelIdentity.model}
                </span>
              ) : (
                <span className="px-2 py-0.5 rounded-full text-[11px] font-mono font-bold border border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
                  Electronics Hardware Verified
                </span>
              )}
            </div>
            <p className="text-[11px] text-zinc-400 mt-0.5">
              Different versions of a product (for example XT and X3D, or different memory sizes) are kept out of this table.
            </p>
          </div>
        </div>

        {priceGapPercent >= 5 && (
          <div className="flex items-center gap-2 flex-shrink-0 px-3 py-1.5 rounded-xl bg-white/[0.04] border border-white/10 font-mono text-[11px] self-start md:self-center">
            <span className="text-zinc-400">Cheapest to dearest:</span>
            <span className="text-emerald-400 font-bold">
              {currencySymbol}{fmt2(priceGap)} (+{priceGapPercent}%)
            </span>
          </div>
        )}
      </div>

      {/* Detailed Pricing & Provenance Table */}
      <div className="apple-glass rounded-3xl overflow-hidden border border-white/10 shadow-sm mb-4">
        <div className="overflow-auto max-h-[80vh]">
          <table className="w-full text-left border-collapse">
            <thead className="sticky top-0 z-10 bg-zinc-950/95 backdrop-blur">
              <tr className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400 border-b border-white/5">
                <th className="py-3 px-5">Retailer</th>
                <th className="py-3 px-5">Price</th>
                <th className="py-3 px-5">MRP / List Price</th>
                <th className="py-3 px-5">Discount %</th>
                <th className="py-3 px-5">Stock</th>
                <th className="py-3 px-5">Status &amp; source</th>
                <th className="py-3 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5 text-xs">
              {displayedListings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-zinc-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <Clock className="w-6 h-6 text-zinc-600" />
                      <p className="text-zinc-400 font-medium">No live competitor pricing available yet.</p>
                      <p className="text-[11px] text-zinc-600">Press &ldquo;Find this product in other stores&rdquo; above to look for it elsewhere.</p>
                    </div>
                  </td>
                </tr>
              ) : (
                displayedListings.map((listing) => {
                  const reason = failureReason(listing);
                  const stale = isStale(listing, now, newest);
                  const failed = !!(listing.scrape_error || "").trim();
                  const muted = (stale || failed) && listing.id !== bestId;
                  const reading = waiting[listing.id] !== undefined;
                  const readInBrowser = needsOwnerBrowser(listing, now, newest);
                  const listingNativePrice = listing.native_price ?? listing.converted_price ?? 0;
                  const listingNativeCurr = listing.native_currency || "USD";
                  // In the display currency when there is an exchange rate; otherwise the store's own price in its own currency.
                  const priceShown = convertOrNative(listingNativePrice, listingNativeCurr, currency);
                  const displayPrice = priceShown.value;
                  const rowSymbol = priceShown.converted ? currencySymbol : getCurrencySymbol(priceShown.currency);
                  const listingNativeMrp = listing.native_original_price ?? listing.native_price ?? listing.converted_original_price ?? listing.converted_price ?? 0;
                  const displayMrp = convertOrNative(listingNativeMrp, listingNativeCurr, currency).value;
                  const rowImage = listing.image_url || product.image_url;
                  const matchBasis = listing.resolution_layer ? String(listing.resolution_layer) : null;

                  return (
                  <tr
                    key={listing.id}
                    onClick={() => onSelectListing(listing)}
                    className={`hover:bg-white/[0.04] cursor-pointer transition-colors ${
                      listing.id === bestId ? "bg-emerald-950/15" : ""
                    } ${muted ? "opacity-85" : ""}`}
                  >
                    <td className="py-3 px-5">
                      <div className="flex items-center gap-3">
                        <div
                          className="w-10 h-10 rounded-xl overflow-hidden flex items-center justify-center flex-shrink-0 border border-black/10 bg-white"
                        >
                          {rowImage ? (
                            <img
                              src={getOptimizedImageUrl(rowImage, false, 96)}
                              alt=""
                              className="max-h-full max-w-full object-contain"
                            />
                          ) : (
                            <ShoppingBag className="w-4 h-4 text-zinc-400" aria-hidden="true" />
                          )}
                        </div>
                        <div className="min-w-0">
                          <div className="font-bold text-white flex items-center gap-2 flex-wrap">
                            <span>{listing.store_name}</span>
                            {conditionLabel(listing) ? (
                              <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-500/15 text-amber-400 border border-amber-500/40">{conditionLabel(listing)}</span>
                            ) : null}
                            {listing.id === bestId ? (
                              <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                                LOWEST PRICE
                              </span>
                            ) : null}
                            {matchBasis ? (
                              <span className="px-1.5 py-0.5 rounded text-[11px] font-semibold bg-white/[0.05] text-zinc-300 border border-white/10" title="How this listing was matched to the product">
                                Matched: {matchBasis}
                              </span>
                            ) : null}
                          </div>
                          <div className="text-[11px] font-mono text-zinc-400">{listing.store_domain}</div>
                          {typeof listing.rating === "number" && listing.rating > 0 ? (
                            <div title="The store's own rating, as its page stated it"><Stars rating={listing.rating} count={listing.review_count} /></div>
                          ) : null}
                          <div className="text-[11px] text-zinc-400 flex items-center gap-1.5 flex-wrap" title={listing.last_scraped_at ?? undefined}>
                            <span>last read {lastReadLabel(listing.last_scraped_at, now)}</span>
                            {stale ? <span className="px-1.5 rounded border border-white/15 text-[11px] font-semibold uppercase tracking-wide text-zinc-400">stale</span> : null}
                          </div>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 px-5 font-mono font-bold text-base">
                      {displayPrice > 0 ? (
                        <div className="flex flex-col">
                          <span className={listing.in_stock === false ? "text-zinc-400 font-semibold" : listing.price_unverified ? "text-zinc-400 italic font-semibold" : muted ? "text-zinc-300 font-semibold" : listing.id === bestId ? "text-emerald-400 font-black" : "text-white"}>
                            {rowSymbol}
                            <AnimatedPrice value={displayPrice} format={fmt2} />
                          </span>
                          {listing.in_stock === false && (
                            <span className="text-[11px] text-zinc-400 font-normal tracking-tight">
                              Out of stock · last seen {rowSymbol}{fmt2(displayPrice)}{listing.last_scraped_at ? ` on ${new Date(listing.last_scraped_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}` : ""}
                            </span>
                          )}
                          {listing.in_stock !== false && !muted && priceShown.converted && minPrice > 0 && displayPrice > minPrice && (
                            <span className="text-[11px] text-amber-400 font-medium tracking-tight">
                              +{currencySymbol}{fmt2(displayPrice - minPrice)} (+{(((displayPrice - minPrice) / minPrice) * 100).toFixed(0)}%)
                            </span>
                          )}
                          {priceShown.converted && listing.native_currency && listing.native_currency !== currency && listing.native_price ? (
                            <span className="text-[11px] text-zinc-400 font-normal">
                              {nativeLabel(listing.native_currency, fmt2(listing.native_price))}
                            </span>
                          ) : null}
                        </div>
                      ) : (
                        <span className="text-zinc-400 text-xs font-normal">No price read yet</span>
                      )}
                    </td>

                    <td className="py-3 px-5 font-mono text-zinc-400">
                      {displayMrp > 0 ? (
                        <div className="flex flex-col">
                          <span className={displayPrice > 0 && displayMrp > displayPrice ? "line-through text-zinc-400" : "text-zinc-300 font-medium"}>
                            {rowSymbol}
                            {fmt2(displayMrp)}
                          </span>
                          {priceShown.converted && listing.native_currency && listing.native_currency !== currency && (listing.native_original_price || listing.native_price) ? (
                            <span className="text-[11px] text-zinc-400 font-normal">
                              {nativeLabel(listing.native_currency, fmt2(listing.native_original_price ?? listing.native_price ?? 0))}
                            </span>
                          ) : null}
                        </div>
                      ) : (
                        "—"
                      )}
                    </td>

                    <td className="py-3 px-5 font-mono">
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
                        <span className="text-zinc-400" title="The store states no list price, so no discount can be shown">—</span>
                      )}
                    </td>

                    <td className="py-3 px-5">
                      {listing.in_stock === undefined || listing.in_stock === null || (listing.in_stock && listing.stock_status === "unknown") ? (
                        <span className="inline-flex items-center gap-1.5 text-zinc-400 font-medium text-xs">
                          <AlertCircle className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>{listing.availability_detail === "conflicting" ? "Stock not confirmed: the store's own data disagrees" : "Stock unknown"}</span>
                        </span>
                      ) : listing.in_stock ? (
                        <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>In Stock</span>
                        </span>
                      ) : (
                        <span className="inline-flex flex-col gap-0.5">
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/25">
                            <AlertCircle className="w-3.5 h-3.5 text-amber-400" aria-hidden="true" />
                            <span>{unavailableLabel(listing)}</span>
                          </span>
                          {listing.availability_detail === "third_party_only" && listing.other_offer_price ? (
                            <span className="text-[11px] text-zinc-400">
                              Third-party seller from {listing.currency || "USD"} {listing.other_offer_price.toLocaleString()}
                            </span>
                          ) : null}
                        </span>
                      )}
                    </td>

                    <td className="py-3 px-5">
                      <div className="flex flex-col items-start gap-1">
                        {reading ? (
                          <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-semibold border border-white/15 bg-white/[0.05] text-zinc-300">
                            <RefreshCw className="w-3 h-3 animate-spin" aria-hidden="true" />
                            Reading in your browser
                          </span>
                        ) : null}
                        {reason && reason.code !== "out_of_stock" ? (
                          <span title={reason.detail} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border border-amber-500/40 bg-amber-500/10 text-amber-400">
                            <AlertCircle className="w-3 h-3 shrink-0" aria-hidden="true" />
                            {reason.label}
                          </span>
                        ) : null}
                        {listing.variant_label && !/^[A-Z0-9]{10}$/.test(listing.variant_label) ? (
                          <span className="text-[11px] text-zinc-400" title="The variant this listing was tracked with">Variant: {listing.variant_label}</span>
                        ) : null}
                        {listing.price_unverified || listing.price_source === "SEARCH_CARD" ? (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border border-amber-500/40 bg-amber-500/10 text-amber-400"
                            title={listing.price_unverified ? "This price did not come from the store's own product page, so it is not counted as the best price. The browser extension reads the product page every few hours and then marks it verified." : "Price from the store's search results; its product page has not been read yet. The browser extension reads it every few hours and then marks it verified."}
                          >
                            <AlertCircle className="w-3 h-3 shrink-0" aria-hidden="true" />
                            Unverified reading
                          </span>
                        ) : (stale || failed) ? (
                          <span className="text-[11px] text-zinc-400" title="This row is not a current reading: it is the last price the store showed, from an earlier read.">
                            {reason && reason.code !== "out_of_stock" ? "Price shown is from the last read" : "Last read, not current"}
                          </span>
                        ) : (
                          <ProvenanceBadge dataSource={listing.data_source} scrapeLayer={listing.scrape_layer_used} />
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-5 text-right">
                      <div className="inline-flex flex-nowrap items-center gap-2 justify-end">
                        <OpenStoreButton
                          listingId={listing.id}
                          url={listing.url}
                          storeName={listing.store_name}
                          readInBrowser={readInBrowser}
                          onRequested={onStoreRequested}
                        />
                        <button
                          type="button"
                          aria-label={`Remove ${listing.store_name} from this product`}
                          onClick={async (e) => {
                            e.stopPropagation();
                            if (await askConfirm(`Remove ${listing.store_name} from this product?`, { confirmLabel: "Remove" })) {
                              try {
                                await unlinkStoreListing(product.id, listing.id);
                                if (onReload) onReload();
                              } catch (err: any) {
                                showAppleToast({ type: "error", message: err?.message || "Failed to remove listing" });
                              }
                            }
                          }}
                          className="inline-flex items-center justify-center min-h-10 min-w-10 rounded-full bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 hover:text-rose-300 border border-rose-500/20 transition-colors"
                          title={`Remove ${listing.store_name} from this product`}
                        >
                          <Trash2 className="w-4 h-4" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
