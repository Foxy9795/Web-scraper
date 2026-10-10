"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { 
  ArrowLeft, 
  ExternalLink, 
  TrendingDown, 
  ShieldCheck, 
  Sparkles, 
  Share2, 
  Check, 
  Store as StoreIcon,
  Tag
} from "lucide-react";
import { PriceChart } from "@/components/PriceChart";
import { ProductImage } from "@/components/ProductImage";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { API_BASE, ProductDetail, StoreListing } from "@/lib/api";
import { cleanStoreUrl } from "@/lib/urlUtils";

interface ShareablePriceClientProps {
  productId: number;
}

export default function ShareablePriceClient({ productId }: ShareablePriceClientProps) {
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const { currency, currencySymbol } = useCurrency();
  // Amounts are in the display currency unless a currency code says otherwise: a listing whose currency has no exchange rate is shown at its own price in its own currency.
  const formatPrice = (val: number, code?: string | null) => `${code && code !== currency ? getCurrencySymbol(code) : currencySymbol}${val.toFixed(2)}`;
  const listingPrice = (l?: StoreListing) =>
    l?.converted_price != null ? formatPrice(l.converted_price)
      : l?.native_price != null ? formatPrice(l.native_price, l.native_currency)
        : l?.price != null ? formatPrice(l.price, l.currency)
          : "N/A";

  useEffect(() => {
    async function loadData() {
      try {
        setLoading(true);
        const res = await fetch(`${API_BASE}/products/${productId}?currency=${currency}`);
        if (!res.ok) throw new Error("Failed to load product data");
        const data = await res.json();
        setProduct(data);
      } catch (err: any) {
        setError(err.message || "Failed to load product history");
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [productId, currency]);

  const handleCopyLink = () => {
    if (typeof window !== "undefined") {
      navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-black text-zinc-100 flex items-center justify-center p-4">
        <div className="text-center space-y-4">
          <div className="inline-block w-12 h-12 border-4 border-sky-500 border-t-transparent rounded-full animate-spin"></div>
          <p className="text-sm text-zinc-400 font-medium">Loading verified price history...</p>
        </div>
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="min-h-screen bg-black text-zinc-100 flex items-center justify-center p-4">
        <div className="max-w-md w-full apple-glass p-8 text-center rounded-3xl space-y-4">
          <p className="text-red-400 text-sm font-semibold">{error || "Product not found"}</p>
          <Link href="/" className="inline-block px-5 py-2.5 bg-sky-500 hover:bg-sky-600 rounded-xl text-xs font-bold text-white transition-all">
            Return to Dashboard
          </Link>
        </div>
      </div>
    );
  }

  const bestListing = product.listings?.[0];
  const dealRating = bestListing?.deal_metrics?.deal_rating || "FAIR_PRICE";
  const isAllTimeLow = bestListing?.deal_metrics?.is_all_time_low || false;
  const historicalLow = bestListing?.deal_metrics?.historical_low_90d;
  const confidenceLabel = bestListing?.deal_metrics?.confidence_label || "Verified Scrape Data";

  return (
    <div className="min-h-screen bg-black text-zinc-100 py-10 px-4 sm:px-6 lg:px-8 selection:bg-sky-500 selection:text-white">
      <div className="max-w-5xl mx-auto space-y-8">
        
        {/* Top Branding Navigation */}
        <div className="flex items-center justify-between">
          <Link 
            href={`/products/${product.id}`}
            aria-label="Open in full PriceHound App"
            className="flex items-center gap-2 text-xs font-semibold text-zinc-400 hover:text-white transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Open in PriceHound
          </Link>

          <div className="flex items-center gap-3">
            <button
              onClick={handleCopyLink}
              aria-label="Copy public chart share link"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-zinc-950/80 border border-zinc-700/60 text-xs font-medium text-zinc-300 hover:text-white hover:border-zinc-700 transition-all"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Share2 className="w-3.5 h-3.5" />}
              {copied ? "Link Copied!" : "Share Chart"}
            </button>
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-sky-500/10 border border-sky-500/30 text-xs font-semibold text-sky-400">
              <span>🐕</span> PriceHound Verified
            </div>
          </div>
        </div>

        {/* Product Showcase Card */}
        <div className="apple-glass rounded-3xl p-6 sm:p-8 border border-white/10 shadow-2xl relative overflow-hidden">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-8 items-center">
            
            {/* Image Column */}
            <div className="md:col-span-4 flex justify-center">
              <div className="relative w-48 h-48 sm:w-60 sm:h-60 rounded-2xl bg-zinc-950/60 p-4 border border-white/5 flex items-center justify-center overflow-hidden">
                {product.image_url ? (
                  <ProductImage 
                    src={product.image_url} 
                    alt={product.title}
                    category={product.category}
                    className="max-w-full max-h-full object-contain drop-shadow-md"
                  />
                ) : (
                  <Tag className="w-16 h-16 text-zinc-600" />
                )}
                {isAllTimeLow && (
                  <div className="absolute top-3 left-3 bg-emerald-500/90 backdrop-blur-md text-white text-[10px] font-bold px-2.5 py-1 rounded-full uppercase tracking-wider shadow-lg flex items-center gap-1">
                    <Sparkles className="w-3 h-3" /> All-Time Low
                  </div>
                )}
              </div>
            </div>

            {/* Info Column */}
            <div className="md:col-span-8 space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold text-sky-400 uppercase tracking-wider">{product.category || "Electronics"}</span>
                {product.brand && (
                  <span className="text-xs text-zinc-400">• {product.brand}</span>
                )}
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-zinc-900 text-zinc-300 font-semibold">
                  {dealRating.replace('_', ' ')}
                </span>
              </div>

              <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight leading-snug">
                {product.title}
              </h1>

              <div className="flex flex-wrap items-baseline gap-4 pt-2">
                <div>
                  <span className="text-xs text-zinc-400 block mb-1">Lowest Tracked Price</span>
                  <div className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                    {listingPrice(bestListing)}
                  </div>
                </div>
                {historicalLow && (
                  <div className="pl-4 border-l border-zinc-800">
                    <span className="text-xs text-zinc-400 block mb-1">90-Day Low</span>
                    <div className="text-lg font-bold text-emerald-400">
                      {formatPrice(historicalLow, bestListing?.deal_metrics?.metrics_currency)}
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2 text-xs text-zinc-400 pt-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                <span>{confidenceLabel} • Authenticated with Zero Mock Data</span>
              </div>

              <div className="pt-2 flex flex-wrap gap-3">
                {bestListing?.url && (
                  <a
                    href={cleanStoreUrl(bestListing.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    referrerPolicy="no-referrer"
                    aria-label={`Visit store page on ${bestListing.store_name || "Retailer"}`}
                    className="inline-flex items-center gap-2 px-5 py-2.5 bg-sky-500 hover:bg-sky-400 text-white rounded-xl text-xs font-bold transition-all shadow-lg shadow-sky-500/20"
                  >
                    <span>View Deal on {bestListing.store_name || "Retailer"}</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
                <Link
                  href={`/products/${product.id}`}
                  aria-label="Track on PriceHound dashboard"
                  className="inline-flex items-center gap-2 px-5 py-2.5 bg-zinc-900 hover:bg-zinc-800 text-zinc-200 rounded-xl text-xs font-semibold transition-all border border-zinc-700"
                >
                  <span>🐕 Track with PriceHound</span>
                </Link>
              </div>
            </div>

          </div>
        </div>

        {/* 90-Day Price History Chart */}
        <div className="apple-glass rounded-3xl p-6 sm:p-8 border border-white/10 shadow-2xl space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <TrendingDown className="w-5 h-5 text-sky-400" />
              90-Day Verified Price History
            </h2>
            <span className="text-xs text-zinc-400">Currency: {currency}</span>
          </div>

          <div className="pt-4">
            <PriceChart 
              history={product.price_history || []} 
              currencySymbol={currencySymbol} 
            />
          </div>
        </div>

        {/* Multi-Store Comparison Matrix */}
        {product.listings && product.listings.length > 1 && (
          <div className="apple-glass rounded-3xl p-6 sm:p-8 border border-white/10 shadow-2xl space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <StoreIcon className="w-5 h-5 text-sky-400" />
              Multi-Store Price Comparison
            </h2>

            <div className="divide-y divide-zinc-800">
              {product.listings.map((l, idx) => (
                <div key={l.id || idx} className="py-3 flex items-center justify-between text-xs sm:text-sm">
                  <div className="flex items-center gap-3">
                    <span className="font-bold text-zinc-200">{l.store_name || "Store"}</span>
                    {idx === 0 && (
                      <span className="bg-emerald-500/20 text-emerald-400 text-[10px] font-bold px-2 py-0.5 rounded-full">
                        LOWEST
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-4">
                    <span className="font-extrabold text-white">
                      {listingPrice(l)}
                    </span>
                    <a
                      href={cleanStoreUrl(l.url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      referrerPolicy="no-referrer"
                      className="text-sky-400 hover:text-sky-300 font-semibold flex items-center gap-1"
                    >
                      Store <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Footer Portfolio / CTA */}
        <div className="text-center py-6 space-y-2">
          <p className="text-xs text-zinc-400 font-medium">
            Powered by <strong>PriceHound Gen 6</strong> — Autonomous Multi-Store Price Intelligence & Anti-Profiling Platform.
          </p>
          <Link href="/" className="text-xs text-sky-400 hover:underline font-semibold">
            Track any product across 850+ stores for free →
          </Link>
        </div>

      </div>
    </div>
  );
}
