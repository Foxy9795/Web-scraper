"use client";

import { OpenStoreButton } from "@/components/OpenStoreButton";
import { needsOwnerBrowser } from "@/lib/listingStatus";
import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ProductDetail, StoreListing, getOptimizedImageUrl } from "@/lib/api";
import { formatLocalDateTime } from "@/lib/dateUtils";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { getCurrencySymbol } from "@/context/CurrencyContext";
import {
  ShieldCheck,
  ShoppingBag,
  Layers,
  Clock,
  Globe,
  ExternalLink,
  X,
} from "lucide-react";

interface ListingProvenanceModalProps {
  selectedListing: StoreListing | null;
  product: ProductDetail;
  currency: string;
  currencySymbol: string;
  themeConfig: any;
  springTransition: any;
  onClose: () => void;
}

export function ListingProvenanceModal({
  selectedListing,
  product,
  currency,
  currencySymbol,
  themeConfig,
  springTransition,
  onClose,
}: ListingProvenanceModalProps) {
  // Captured once when the modal mounts: reading the clock during render is impure (react-hooks/purity)
  const [openedAt] = useState(() => Date.now());
  // Dynamically calculate provenance confidence score based on scrape recency and data source
  const calculateConfidence = () => {
    if (!selectedListing) return { score: 0, label: "Unavailable", color: "text-rose-400" };
    const src = (selectedListing.data_source || "").toLowerCase();
    if (src === "unavailable") return { score: 0, label: "Unreachable", color: "text-rose-400" };
    if (src === "flagged_anomaly") return { score: 40, label: "Flagged Anomaly for Review", color: "text-amber-400" };
    if (src === "manual_override") return { score: 90, label: "Manual Verified", color: "text-amber-400" };
    if (src === "stale") return { score: 65, label: "Cached (Stale)", color: "text-zinc-400" };

    // No invented percentage: how fresh the reading is is the honest signal.
    const hoursAgo = selectedListing.last_scraped_at ? (openedAt - new Date(selectedListing.last_scraped_at).getTime()) / (1000 * 60 * 60) : null;
    const label = hoursAgo === null ? "Read from the store" : hoursAgo < 1 ? "Read less than an hour ago" : hoursAgo < 48 ? `Read ${Math.round(hoursAgo)} hours ago` : `Read ${Math.round(hoursAgo / 24)} days ago`;
    return { score: 0, label, color: hoursAgo !== null && hoursAgo > 72 ? "text-amber-400" : "text-emerald-400" };
  };

  const confidence = calculateConfidence();

  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    if (selectedListing) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selectedListing, onClose]);

  // Body scroll locking when open
  React.useEffect(() => {
    if (selectedListing) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [selectedListing]);

  return (
    <AnimatePresence>
      {selectedListing && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4"
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby="provenance-modal-title"
            initial={{ scale: 0.95, opacity: 0, y: 10 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.95, opacity: 0, y: 10 }}
            transition={springTransition}
            onClick={(e) => e.stopPropagation()}
            className="apple-glass rounded-3xl p-6 sm:p-8 max-w-lg w-full shadow-2xl border border-white/10 relative"
          >
            {/* Close Button */}
            <button
              type="button"
              aria-label="Close tracking telemetry modal"
              onClick={onClose}
              className="absolute top-4 right-4 p-2 rounded-full text-zinc-400 hover:text-white hover:bg-white/10 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>

            {/* Modal Header */}
            <div className="flex items-center gap-2 mb-2 text-cyan-400 text-xs font-semibold tracking-wider uppercase">
              <ShieldCheck className="w-4 h-4" />
              <span>Live Tracked Data Provenance</span>
            </div>

            <h3 id="provenance-modal-title" className="text-xl font-bold text-white tracking-tight mb-4">
              {selectedListing.store_name} Tracking Telemetry
            </h3>

            {/* Product Image & Store Card */}
            <div className="flex items-center gap-4 p-4 rounded-2xl bg-white/[0.03] border border-white/5 mb-6">
              <div
                className="w-20 h-20 rounded-xl overflow-hidden flex items-center justify-center flex-shrink-0 border border-white/10"
                style={{ background: themeConfig.imageBackdropGradient }}
              >
                {product.image_url ? (
                  <img
                    src={getOptimizedImageUrl(product.image_url, true)}
                    alt={product.title}
                    className="max-h-full max-w-full object-contain filter drop-shadow-md"
                  />
                ) : (
                  <ShoppingBag className="w-6 h-6 text-zinc-600" />
                )}
              </div>
              <div className="min-w-0">
                <div className="text-xs font-bold text-white line-clamp-2 mb-1">{product.title}</div>
                <div className="text-[11px] font-mono text-zinc-400">
                  Store: {selectedListing.store_domain}
                </div>
                <div className={`text-[10px] mt-0.5 ${selectedListing.stock_status === "unknown" ? "text-amber-400" : selectedListing.in_stock ? "text-emerald-400" : "text-rose-400"}`}>
                  Status:{" "}
                  {selectedListing.stock_status === "unknown"
                    ? "Stock not stated by the store (last known: " + (selectedListing.in_stock ? "in stock" : "out of stock") + ")"
                    : selectedListing.in_stock
                      ? "In stock"
                      : "Out of stock"}
                </div>
                {(selectedListing.condition && selectedListing.condition !== "new") && (
                  <div className="text-[10px] text-amber-300 mt-0.5 uppercase font-semibold">{selectedListing.condition}</div>
                )}
                {selectedListing.seller_name && (
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    Sold by {selectedListing.seller_name}
                    {selectedListing.seller_type === "marketplace" && " (marketplace seller)"}
                    {selectedListing.seller_type === "first_party" && " (the store itself)"}
                  </div>
                )}
                {selectedListing.shipping_cost != null && (
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    {selectedListing.shipping_cost === 0 ? "Free shipping" : `Shipping ${selectedListing.native_currency} ${selectedListing.shipping_cost.toFixed(2)}`}
                    {selectedListing.landed_price != null && selectedListing.shipping_cost > 0 && ` · total ${selectedListing.native_currency} ${selectedListing.landed_price.toFixed(2)}`}
                  </div>
                )}
                {selectedListing.shipping_cost == null && selectedListing.free_shipping_threshold != null && (
                  <div className="text-[10px] text-zinc-400 mt-0.5">Free shipping over {selectedListing.native_currency} {selectedListing.free_shipping_threshold.toFixed(2)}</div>
                )}
                {selectedListing.coupon_text && (
                  <div className="text-[10px] text-emerald-300 mt-0.5" title={selectedListing.coupon_text}>
                    Coupon{selectedListing.coupon_code ? ` ${selectedListing.coupon_code}` : ""}
                    {selectedListing.coupon_price != null && `: ${selectedListing.native_currency} ${selectedListing.coupon_price.toFixed(2)} if it applies`}
                  </div>
                )}
                {selectedListing.price_offer_expired && (
                  <div className="text-[10px] text-rose-300 mt-0.5">The store&apos;s price offer has expired ({selectedListing.price_valid_until})</div>
                )}
                {(selectedListing.price_source || selectedListing.price_corroboration) && (
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    Price source: {selectedListing.price_source ?? "n/a"}
                    {selectedListing.price_corroboration === "agree" && " · confirmed by page meta"}
                    {selectedListing.price_corroboration === "conflict" && " · page meta disagrees"}
                  </div>
                )}
              </div>
            </div>

            {/* Pricing & Discount Grid */}
            <div className="grid grid-cols-3 gap-3 mb-6">
              <div className="apple-glass rounded-2xl p-3 border border-white/5">
                <div className="text-[10px] font-semibold text-zinc-400 uppercase">Price</div>
                <div className={`text-lg font-black ${themeConfig.accentText} mt-0.5`}>
                  {selectedListing.converted_price
                    ? `${currencySymbol}${selectedListing.converted_price.toFixed(2)}`
                    : selectedListing.native_price
                      // no exchange rate to the display currency: the store's own price in its own currency
                      ? `${getCurrencySymbol(selectedListing.native_currency)}${selectedListing.native_price.toFixed(2)}`
                      : "N/A"}
                </div>
                {selectedListing.converted_price && selectedListing.native_currency !== currency && selectedListing.native_price && (
                  <div className="text-[9px] text-zinc-500 font-mono">
                    {selectedListing.native_currency} {selectedListing.native_price.toFixed(2)}
                  </div>
                )}
              </div>

              <div className="apple-glass rounded-2xl p-3 border border-white/5">
                <div className="text-[10px] font-semibold text-zinc-400 uppercase">Original MRP</div>
                <div className={`text-lg font-bold mt-0.5 font-mono ${
                  selectedListing.converted_original_price && selectedListing.converted_original_price > (selectedListing.converted_price || 0)
                    ? "text-zinc-400 line-through"
                    : "text-zinc-200"
                }`}>
                  {selectedListing.converted_price ? currencySymbol : getCurrencySymbol(selectedListing.native_currency)}
                  {selectedListing.converted_price
                    ? (selectedListing.converted_original_price || selectedListing.converted_price || 0).toFixed(2)
                    : (selectedListing.native_original_price || selectedListing.native_price || 0).toFixed(2)}
                </div>
                {selectedListing.converted_price && selectedListing.native_currency !== currency && (
                  <div className="text-[9px] text-zinc-500 font-mono">
                    {selectedListing.native_currency} {(selectedListing.native_original_price || selectedListing.native_price || 0).toFixed(2)}
                  </div>
                )}
              </div>

              <div className="apple-glass rounded-2xl p-3 border border-white/5">
                <div className="text-[10px] font-semibold text-zinc-400 uppercase">Discount %</div>
                <div className="text-lg font-black text-rose-400 mt-0.5">
                  {selectedListing.discount_percent && selectedListing.discount_percent > 0
                    ? `-${Math.round(selectedListing.discount_percent)}%`
                    : "0%"}
                </div>
                <div className="text-[9px] text-emerald-400 font-medium">
                  {selectedListing.discount_percent && selectedListing.discount_percent > 0
                    ? "Active Savings"
                    : "Standard Price"}
                </div>
              </div>
            </div>

            {/* Tracking Telemetry Details */}
            <div className="space-y-2.5 text-xs border-t border-white/5 pt-4 mb-6">
              <div className="flex items-center justify-between text-zinc-300">
                <span className="text-zinc-500 flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-cyan-400" /> Read by:
                </span>
                <span className="font-mono text-[11px] text-white">
                  {selectedListing.scrape_layer_used || "not recorded"}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className="text-zinc-500 flex items-center gap-1.5">
                  <ShieldCheck className={`w-3.5 h-3.5 ${confidence.color}`} /> Freshness:
                </span>
                <span className={`font-bold font-mono text-xs ${confidence.color}`}>
                  {confidence.label}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className="text-zinc-500 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-amber-400" /> Last Verified:
                </span>
                <span className="font-mono text-[11px] text-zinc-300">
                  {selectedListing.last_scraped_at
                    ? formatLocalDateTime(selectedListing.last_scraped_at)
                    : "Real-time Live Sync"}
                </span>
              </div>

              <div className="flex items-center justify-between text-zinc-300">
                <span className="text-zinc-500 flex items-center gap-1.5">
                  <Globe className="w-3.5 h-3.5 text-zinc-400" /> Target Domain:
                </span>
                <span className="font-mono text-[11px] text-zinc-300 truncate max-w-[200px]">
                  {selectedListing.store_domain}
                </span>
              </div>
            </div>

            {/* Actions */}
            <div className="flex items-center justify-between gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2.5 rounded-full text-xs font-medium text-zinc-400 hover:text-white transition-colors"
              >
                Close
              </button>
              <OpenStoreButton
                listingId={selectedListing.id}
                url={selectedListing.url}
                storeName={selectedListing.store_name}
                readInBrowser={needsOwnerBrowser(selectedListing)}
                className={`apple-button gap-2 px-6 min-h-10 ${themeConfig.buttonPrimary} shadow-lg shadow-emerald-500/20 font-bold`}
              >
                <span>Visit {selectedListing.store_name} Store</span>
                <ExternalLink className="w-3.5 h-3.5 stroke-[2.5]" aria-hidden="true" />
              </OpenStoreButton>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
