"use client";

import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Layers,
  MapPin,
  CheckCircle2,
  XCircle,
  Truck,
  Store as StoreIcon,
  RefreshCw,
  ExternalLink,
  ChevronRight,
  ShieldCheck,
  Zap,
  Tag,
  Users,
  Award,
  Sparkles,
  Scale,
  TrendingDown,
  AlertTriangle,
} from "lucide-react";
import {
  StoreListing,
  ProductVariantItem,
  ProductMatrixResponse,
  GeoQuoteResponse,
  BuyBoxResponse,
  AutonomaResponse,
  ArbitrageResponse,
  ArbitrageCompetitorItem,
  fetchVariantMatrix,
  fetchGeoQuote,
  fetchBuyBoxIntelligence,
  fetchAutonomaMaster,
  fetchCrossStoreArbitrage,
} from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

interface EnterprisePdpSuiteProps {
  listings: StoreListing[];
  defaultUrl?: string;
}

export function EnterprisePdpSuite({ listings, defaultUrl }: EnterprisePdpSuiteProps) {
  const { currency, currencySymbol, formatPrice } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();

  const [activeTab, setActiveTab] = useState<"matrix" | "geo" | "buybox" | "autonoma" | "arbitrage">("matrix");
  const [selectedUrl, setSelectedUrl] = useState<string>(
    defaultUrl || (listings.length > 0 ? listings[0].url : "")
  );

  // Variant Matrix state
  const [matrixData, setMatrixData] = useState<ProductMatrixResponse | null>(null);
  const [isLoadingMatrix, setIsLoadingMatrix] = useState(false);
  const [matrixError, setMatrixError] = useState<string | null>(null);
  const [selectedVariant, setSelectedVariant] = useState<ProductVariantItem | null>(null);

  // Geo-Inventory state
  const [postalCode, setPostalCode] = useState("90210");
  const [geoData, setGeoData] = useState<GeoQuoteResponse | null>(null);
  const [isLoadingGeo, setIsLoadingGeo] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  // BuyBox & Marketplace state
  const [buyBoxData, setBuyBoxData] = useState<BuyBoxResponse | null>(null);
  const [isLoadingBuyBox, setIsLoadingBuyBox] = useState(false);
  const [buyBoxError, setBuyBoxError] = useState<string | null>(null);

  // Autonoma Master state
  const [autonomaData, setAutonomaData] = useState<AutonomaResponse | null>(null);
  const [isLoadingAutonoma, setIsLoadingAutonoma] = useState(false);
  const [autonomaError, setAutonomaError] = useState<string | null>(null);

  // Arbitrage Radar state
  const [arbitrageData, setArbitrageData] = useState<ArbitrageResponse | null>(null);
  const [isLoadingArbitrage, setIsLoadingArbitrage] = useState(false);
  const [arbitrageError, setArbitrageError] = useState<string | null>(null);

  const handleFetchArbitrage = async () => {
    const urls = listings.map((l) => l.url).filter(Boolean);
    if (urls.length < 2) {
      if (selectedUrl && !urls.includes(selectedUrl)) {
        urls.push(selectedUrl);
      }
    }
    if (urls.length < 2) {
      setArbitrageError("Cross-Store Arbitrage requires at least 2 tracked store listings for this product.");
      return;
    }
    playClickSound();
    setIsLoadingArbitrage(true);
    setArbitrageError(null);
    try {
      const res = await fetchCrossStoreArbitrage(urls.slice(0, 10), currency);
      setArbitrageData(res);
    } catch (e: any) {
      setArbitrageError(e.message || "Failed to execute cross-store arbitrage analysis.");
    } finally {
      setIsLoadingArbitrage(false);
    }
  };

  const handleScanMatrix = async () => {
    if (!selectedUrl) return;
    playClickSound();
    setIsLoadingMatrix(true);
    setMatrixError(null);
    try {
      const res = await fetchVariantMatrix(selectedUrl, currency);
      setMatrixData(res);
      if (res.variants && res.variants.length > 0) {
        setSelectedVariant(res.variants[0]);
      }
    } catch (e: any) {
      setMatrixError(e.message || "Failed to extract variant matrix.");
    } finally {
      setIsLoadingMatrix(false);
    }
  };

  const handleCheckGeo = async () => {
    if (!selectedUrl || !postalCode.trim()) return;
    playClickSound();
    setIsLoadingGeo(true);
    setGeoError(null);
    try {
      const res = await fetchGeoQuote(selectedUrl, postalCode.trim());
      setGeoData(res);
    } catch (e: any) {
      setGeoError(e.message || "Failed to resolve hyper-local inventory.");
    } finally {
      setIsLoadingGeo(false);
    }
  };

  const handleFetchBuyBox = async () => {
    if (!selectedUrl) return;
    playClickSound();
    setIsLoadingBuyBox(true);
    setBuyBoxError(null);
    try {
      const res = await fetchBuyBoxIntelligence(selectedUrl, currency);
      setBuyBoxData(res);
    } catch (e: any) {
      setBuyBoxError(e.message || "Failed to extract Buy-Box intelligence.");
    } finally {
      setIsLoadingBuyBox(false);
    }
  };

  const handleRunAutonoma = async () => {
    if (!selectedUrl) return;
    playClickSound();
    setIsLoadingAutonoma(true);
    setAutonomaError(null);
    try {
      const res = await fetchAutonomaMaster(selectedUrl, postalCode.trim() || "90210", currency);
      setAutonomaData(res);
    } catch (e: any) {
      setAutonomaError(e.message || "Failed to execute Autonoma master scrape.");
    } finally {
      setIsLoadingAutonoma(false);
    }
  };

  return (
    <div className="apple-glass rounded-3xl p-6 sm:p-8 border border-white/10 shadow-2xl relative overflow-hidden mt-8">
      {/* Subtle ambient gradient */}
      <div className="absolute top-0 right-0 w-96 h-96 bg-emerald-500/5 rounded-full blur-3xl pointer-events-none" />

      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-white/5">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold tracking-wider uppercase bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Zap className="w-3 h-3" />
              Institutional Telemetry V2
            </span>
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">Enterprise Scraper Intelligence</h2>
          <p className="text-xs text-zinc-400 mt-0.5">
            Combinatorics, Buy-Box winner attribution, stackable coupon discounts & hyper-local pickup
          </p>
        </div>

        {/* Tab switcher */}
        <div className="inline-flex flex-wrap p-1 rounded-2xl bg-black/40 border border-white/5 backdrop-blur-xl gap-1">
          <button
            type="button"
            onClick={() => {
              playClickSound();
              setActiveTab("matrix");
            }}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 ${
              activeTab === "matrix"
                ? "bg-white/10 text-white shadow-lg border border-white/10"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>Variant Matrix</span>
          </button>
          <button
            type="button"
            onClick={() => {
              playClickSound();
              setActiveTab("geo");
            }}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 ${
              activeTab === "geo"
                ? "bg-white/10 text-white shadow-lg border border-white/10"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <MapPin className="w-3.5 h-3.5" />
            <span>Geo & Pickup</span>
          </button>
          <button
            type="button"
            onClick={() => {
              playClickSound();
              setActiveTab("buybox");
              if (!buyBoxData) handleFetchBuyBox();
            }}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 ${
              activeTab === "buybox"
                ? "bg-white/10 text-white shadow-lg border border-white/10"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Users className="w-3.5 h-3.5" />
            <span>Buy-Box & Coupons</span>
          </button>
          <button
            type="button"
            onClick={() => {
              playClickSound();
              setActiveTab("autonoma");
              if (!autonomaData) handleRunAutonoma();
            }}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 ${
              activeTab === "autonoma"
                ? "bg-gradient-to-r from-emerald-500/20 to-teal-500/20 text-white shadow-lg border border-emerald-500/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
            <span>Autonoma Master</span>
          </button>
          <button
            type="button"
            onClick={() => {
              playClickSound();
              setActiveTab("arbitrage");
              if (!arbitrageData && listings.length >= 2) handleFetchArbitrage();
            }}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 ${
              activeTab === "arbitrage"
                ? "bg-gradient-to-r from-purple-500/20 to-indigo-500/20 text-white shadow-lg border border-purple-500/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Scale className="w-3.5 h-3.5 text-purple-400" />
            <span>Arbitrage Radar</span>
          </button>
        </div>
      </div>

      {/* Retailer Selector Bar */}
      <div className="mt-6 flex flex-col sm:flex-row items-start sm:items-center gap-3">
        <label className="text-xs font-medium text-zinc-400 shrink-0">Retailer Target:</label>
        <select
          value={selectedUrl}
          onChange={(e) => setSelectedUrl(e.target.value)}
          className="flex-1 bg-black/40 border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-emerald-500/50 transition-colors w-full sm:w-auto"
        >
          {listings.map((l) => (
            <option key={l.id} value={l.url} className="bg-zinc-900 text-white">
              {l.store_name} — {l.formatted_price || `$${l.native_price || l.converted_price || "0"}`} ({l.store_domain})
            </option>
          ))}
          {defaultUrl && !listings.some((l) => l.url === defaultUrl) && (
            <option value={defaultUrl} className="bg-zinc-900 text-white">
              Current Page URL
            </option>
          )}
        </select>
      </div>

      {/* Tab 1: Multi-Variant Matrix */}
      {activeTab === "matrix" && (
        <div className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
            <p className="text-xs text-zinc-400">
              Extract every size, color, style permutation, individual variant SKU, and stock availability directly from the retailer.
            </p>
            <button
              type="button"
              disabled={isLoadingMatrix || !selectedUrl}
              onClick={handleScanMatrix}
              className={`apple-button inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white shadow-md transition-all ${
                themeConfig.buttonPrimary
              } ${isLoadingMatrix ? "opacity-60 cursor-not-allowed" : ""}`}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingMatrix ? "animate-spin" : ""}`} />
              <span>{isLoadingMatrix ? "Scanning Variant Matrix..." : "Extract Full Variant Matrix"}</span>
            </button>
          </div>

          {matrixError && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300 mb-4">
              {matrixError}
            </div>
          )}

          {matrixData && (
            <div className="space-y-4">
              {/* Matrix Stats Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Total Permutations</div>
                  <div className="text-lg font-bold text-white mt-0.5">{matrixData.total_variants}</div>
                </div>
                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">In-Stock Variants</div>
                  <div className="text-lg font-bold text-emerald-400 mt-0.5">{matrixData.in_stock_variants}</div>
                </div>
                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Price Range</div>
                  <div className="text-lg font-bold text-white mt-0.5">
                    {formatPrice(matrixData.min_price)} — {formatPrice(matrixData.max_price)}
                  </div>
                </div>
                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Resolution Engine</div>
                  <div className="text-xs font-semibold text-zinc-300 mt-1 truncate">
                    {matrixData.layer_used || "COMBINATORICS_V2"}
                  </div>
                </div>
              </div>

              {/* Variant Chips Grid */}
              <div className="p-4 rounded-2xl bg-black/30 border border-white/5">
                <div className="text-xs font-semibold text-zinc-300 mb-3 flex items-center justify-between">
                  <span>Available Variant SKUs ({matrixData.variants.length})</span>
                  <span className="text-[11px] text-zinc-500">Click a variant to view authentic details</span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-72 overflow-y-auto pr-1">
                  {matrixData.variants.map((v) => {
                    const isSelected = selectedVariant?.variant_id === v.variant_id;
                    return (
                      <button
                        key={v.variant_id}
                        type="button"
                        onClick={() => setSelectedVariant(v)}
                        className={`p-3 rounded-xl text-left border transition-all flex items-center justify-between gap-3 ${
                          isSelected
                            ? "bg-emerald-500/10 border-emerald-500/40 text-white shadow-lg"
                            : "bg-white/[0.02] border-white/5 text-zinc-300 hover:bg-white/[0.05] hover:border-white/10"
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-medium text-white truncate">{v.title}</div>
                          <div className="text-[10px] text-zinc-400 mt-0.5 flex items-center gap-2">
                            <span>SKU: {v.sku || v.variant_id}</span>
                            {v.in_stock ? (
                              <span className="text-emerald-400 font-medium flex items-center gap-0.5">
                                <CheckCircle2 className="w-2.5 h-2.5" /> In Stock
                              </span>
                            ) : (
                              <span className="text-rose-400 font-medium flex items-center gap-0.5">
                                <XCircle className="w-2.5 h-2.5" /> Out of Stock
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div className="text-xs font-bold text-white">{formatPrice(v.price)}</div>
                          {v.original_price && v.original_price > v.price && (
                            <div className="text-[10px] text-zinc-500 line-through">
                              {formatPrice(v.original_price)}
                            </div>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Selected Variant Inspector Card */}
              {selectedVariant && (
                <div className="p-4 rounded-2xl bg-white/[0.04] border border-white/10 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                  <div>
                    <div className="text-xs font-bold text-white">{selectedVariant.title}</div>
                    <div className="text-xs text-zinc-400 mt-0.5 flex flex-wrap items-center gap-3">
                      <span>Unique ID: {selectedVariant.variant_id}</span>
                      {selectedVariant.sku && <span>SKU: {selectedVariant.sku}</span>}
                      <span>Status: {selectedVariant.in_stock ? "Available to Buy" : "Backorder / Sold Out"}</span>
                    </div>
                  </div>
                  <a
                    href={selectedVariant.url || selectedUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="apple-button inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-white/10 hover:bg-white/20 text-white transition-colors shrink-0"
                  >
                    <span>View Variant at Retailer</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Geo-Inventory & In-Store Pickup */}
      {activeTab === "geo" && (
        <div className="mt-6">
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 mb-6">
            <div className="flex-1 w-full sm:w-auto">
              <label className="text-xs font-medium text-zinc-400 block mb-1">
                Enter Postal Code / Delivery PIN Code:
              </label>
              <div className="relative">
                <MapPin className="w-4 h-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                  placeholder="e.g. 90210, 10001, 560001"
                  className="w-full pl-9 pr-3 py-2 bg-black/40 border border-white/10 rounded-xl text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500/50 transition-colors"
                />
              </div>
            </div>

            <button
              type="button"
              disabled={isLoadingGeo || !selectedUrl || !postalCode.trim()}
              onClick={handleCheckGeo}
              className={`apple-button mt-4 sm:mt-5 inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white shadow-md transition-all shrink-0 ${
                themeConfig.buttonPrimary
              } ${isLoadingGeo ? "opacity-60 cursor-not-allowed" : ""}`}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingGeo ? "animate-spin" : ""}`} />
              <span>{isLoadingGeo ? "Querying Local Hub..." : "Check Local Pickup & Stock"}</span>
            </button>
          </div>

          {geoError && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300 mb-4">
              {geoError}
            </div>
          )}

          {geoData && (
            <div className="space-y-4">
              {/* Pickup & Delivery Status Badges */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className={`p-4 rounded-2xl border ${
                  geoData.in_stock_for_pickup
                    ? "bg-emerald-500/10 border-emerald-500/30"
                    : "bg-white/[0.02] border-white/5"
                }`}>
                  <div className="flex items-center gap-2.5">
                    <StoreIcon className={`w-5 h-5 ${geoData.in_stock_for_pickup ? "text-emerald-400" : "text-zinc-500"}`} />
                    <div>
                      <div className="text-xs font-bold text-white">In-Store & Curbside Pickup</div>
                      <div className="text-[11px] text-zinc-400 mt-0.5">
                        {geoData.in_stock_for_pickup ? (
                          <span className="text-emerald-400 font-medium">
                            Ready for Pickup {geoData.nearest_pickup_store ? `at ${geoData.nearest_pickup_store}` : "at nearest store"}
                          </span>
                        ) : (
                          "Pickup not currently eligible at this location"
                        )}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5">
                  <div className="flex items-center gap-2.5">
                    <Truck className="w-5 h-5 text-sky-400" />
                    <div>
                      <div className="text-xs font-bold text-white">Direct-to-Door Delivery</div>
                      <div className="text-[11px] text-zinc-400 mt-0.5">
                        {geoData.in_stock_for_delivery ? (
                          <span className="text-sky-400 font-medium">Eligible for Delivery to {geoData.postal_code}</span>
                        ) : (
                          "Delivery restricted for this ZIP code"
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Fulfillment Option breakdown */}
              <div className="p-4 rounded-2xl bg-black/30 border border-white/5 space-y-2">
                <div className="text-xs font-semibold text-zinc-300 mb-2">Fulfillment Schedule Breakdown</div>
                {geoData.fulfillment_options.map((opt, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex items-center justify-between gap-4 text-xs"
                  >
                    <div className="flex items-center gap-2.5">
                      {opt.fulfillment_type === "STORE_PICKUP" ? (
                        <StoreIcon className="w-4 h-4 text-emerald-400" />
                      ) : (
                        <Truck className="w-4 h-4 text-sky-400" />
                      )}
                      <div>
                        <span className="font-semibold text-white">
                          {opt.fulfillment_type.replace(/_/g, " ")}
                        </span>
                        {opt.store_name && <span className="text-zinc-400"> • {opt.store_name}</span>}
                        {opt.estimated_arrival && (
                          <span className="text-zinc-500 block text-[11px]">{opt.estimated_arrival}</span>
                        )}
                      </div>
                    </div>
                    <div className="text-right font-bold text-white">
                      {opt.cost === 0 ? <span className="text-emerald-400">FREE</span> : formatPrice(opt.cost)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Buy-Box Winner & Stackable Deals */}
      {activeTab === "buybox" && (
        <div className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
            <p className="text-xs text-zinc-400">
              Merchant attribution, 1P vs 3P marketplace allocations, feedback reputation scores, and digital clip coupons.
            </p>
            <button
              type="button"
              disabled={isLoadingBuyBox || !selectedUrl}
              onClick={handleFetchBuyBox}
              className={`apple-button inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white shadow-md transition-all ${
                themeConfig.buttonPrimary
              } ${isLoadingBuyBox ? "opacity-60 cursor-not-allowed" : ""}`}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingBuyBox ? "animate-spin" : ""}`} />
              <span>{isLoadingBuyBox ? "Analyzing Buy Box..." : "Refresh Buy-Box Intelligence"}</span>
            </button>
          </div>

          {buyBoxError && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300 mb-4">
              {buyBoxError}
            </div>
          )}

          {buyBoxData && (
            <div className="space-y-4">
              {/* Buy-Box & Merchant Card */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-xs font-semibold text-zinc-400 flex items-center gap-1.5 mb-2">
                    <Award className="w-4 h-4 text-emerald-400" />
                    <span>Winning Merchant Attribution</span>
                  </div>
                  <div className="text-base font-bold text-white">{buyBoxData.buybox_winner.seller_name || "First-Party Retailer"}</div>
                  <div className="text-xs text-zinc-400 mt-1 flex flex-wrap gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-[10px]">
                      {buyBoxData.buybox_winner.fulfillment_model.replace(/_/g, " ")}
                    </span>
                    <span>Ships: {buyBoxData.buybox_winner.ships_from || "Retailer Logistics"}</span>
                  </div>
                  {buyBoxData.buybox_winner.seller_positive_rating != null && (
                    <div className="text-xs text-emerald-400 mt-2 font-medium">
                      ★ {buyBoxData.buybox_winner.seller_positive_rating}% positive feedback
                      {buyBoxData.buybox_winner.seller_total_ratings && (
                        <span className="text-zinc-500"> ({buyBoxData.buybox_winner.seller_total_ratings.toLocaleString()} reviews)</span>
                      )}
                    </div>
                  )}
                </div>

                {/* Promotional Coupon & Landed Price Card */}
                <div className="p-4 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-xs font-semibold text-zinc-400 flex items-center gap-1.5 mb-2">
                    <Tag className="w-4 h-4 text-amber-400" />
                    <span>Promotional Stacking & Landed Price</span>
                  </div>
                  <div className="flex items-baseline justify-between">
                    <div>
                      <div className="text-xs text-zinc-400">Net Effective Price</div>
                      <div className="text-lg font-bold text-emerald-400">
                        {formatPrice(buyBoxData.promotion_and_landed_pricing.net_effective_price)}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-zinc-400">True Landed (with shipping)</div>
                      <div className="text-sm font-semibold text-white">
                        {formatPrice(buyBoxData.promotion_and_landed_pricing.true_landed_price)}
                      </div>
                    </div>
                  </div>
                  {buyBoxData.promotion_and_landed_pricing.has_active_promotion ? (
                    <div className="mt-2.5 p-2 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-300">
                      ★ {buyBoxData.promotion_and_landed_pricing.coupon_text || "Coupon Applied"}
                      {buyBoxData.promotion_and_landed_pricing.discount_amount > 0 && (
                        <span> — Saves {formatPrice(buyBoxData.promotion_and_landed_pricing.discount_amount)}</span>
                      )}
                    </div>
                  ) : (
                    <div className="text-xs text-zinc-500 mt-2">No additional digital clip coupons active</div>
                  )}
                </div>
              </div>

              {/* Competing Marketplace Sellers Table */}
              {buyBoxData.competing_marketplace_offers.length > 0 && (
                <div className="p-4 rounded-2xl bg-black/30 border border-white/5">
                  <div className="text-xs font-semibold text-zinc-300 mb-3">
                    Other Marketplace Sellers on this Listing ({buyBoxData.competing_marketplace_offers.length})
                  </div>
                  <div className="space-y-2">
                    {buyBoxData.competing_marketplace_offers.map((s, idx) => (
                      <div
                        key={idx}
                        className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex items-center justify-between gap-4 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-white">{s.seller_name}</div>
                          <div className="text-[11px] text-zinc-400">
                            {s.condition} {s.shipping_cost === 0 ? "• Free Shipping" : `• +${formatPrice(s.shipping_cost)} ship`}
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="font-bold text-white">{formatPrice(s.price)}</div>
                          {s.price_delta_vs_winner !== 0 && (
                            <div className={`text-[10px] font-medium ${s.price_delta_vs_winner > 0 ? "text-rose-400" : "text-emerald-400"}`}>
                              {s.price_delta_vs_winner > 0 ? `+${formatPrice(s.price_delta_vs_winner)}` : formatPrice(s.price_delta_vs_winner)}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 4: Autonoma Master */}
      {activeTab === "autonoma" && (
        <div className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
            <p className="text-xs text-zinc-400">
              The full institutional cascade: Zero-DOM Mobile API → Semantic DOM Proximity → Variant Permutations → Geo Fulfillment → Buy Box attribution.
            </p>
            <button
              type="button"
              disabled={isLoadingAutonoma || !selectedUrl}
              onClick={handleRunAutonoma}
              className="apple-button inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold text-white shadow-md transition-all bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingAutonoma ? "animate-spin" : ""}`} />
              <span>{isLoadingAutonoma ? "Executing Master Pipeline..." : "Execute Autonoma Master Scrape"}</span>
            </button>
          </div>

          {autonomaError && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-300 mb-4">
              {autonomaError}
            </div>
          )}

          {autonomaData && (
            <div className="space-y-4">
              {/* Telemetry Dashboard Banner */}
              <div className="p-4 rounded-2xl bg-gradient-to-r from-emerald-500/10 to-teal-500/10 border border-emerald-500/30 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-xs font-semibold text-emerald-400">Execution Telemetry</div>
                  <div className="text-lg font-bold text-white mt-0.5">{autonomaData.title}</div>
                  <div className="text-xs text-zinc-400 mt-1">
                    Layer: {autonomaData.provenance.resolution_layer} • Latency: {autonomaData.provenance.execution_duration_ms}ms • LCA Distance: {autonomaData.provenance.lca_graph_distance}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xs text-zinc-400">Semantic Confidence</div>
                  <div className="text-2xl font-black text-emerald-400">
                    {Math.round(autonomaData.provenance.semantic_confidence * 100)}%
                  </div>
                </div>
              </div>

              {/* Autonoma Summary Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Effective Net Price</div>
                  <div className="text-xl font-bold text-emerald-400 mt-1">
                    {formatPrice(autonomaData.pricing.net_effective_price)}
                  </div>
                  {autonomaData.pricing.coupon_discount > 0 && (
                    <div className="text-[10px] text-amber-400 mt-0.5">
                      Coupon saved {formatPrice(autonomaData.pricing.coupon_discount)}
                    </div>
                  )}
                </div>

                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Buy Box Merchant</div>
                  <div className="text-sm font-bold text-white mt-1 truncate">
                    {autonomaData.buybox_and_marketplace.buybox_winner || "First-Party Retailer"}
                  </div>
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    {autonomaData.buybox_and_marketplace.fulfillment_model.replace(/_/g, " ")}
                  </div>
                </div>

                <div className="p-3.5 rounded-2xl bg-white/[0.03] border border-white/5">
                  <div className="text-[11px] text-zinc-400">Local Store Pickup</div>
                  <div className="text-sm font-bold text-white mt-1">
                    {autonomaData.hyper_local_fulfillment.in_stock_for_pickup ? (
                      <span className="text-emerald-400">Ready in Store</span>
                    ) : (
                      <span className="text-zinc-500">Shipping Only</span>
                    )}
                  </div>
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    ZIP: {autonomaData.hyper_local_fulfillment.postal_code}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 5: Cross-Store Arbitrage Radar */}
      {activeTab === "arbitrage" && (
        <div className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
            <p className="text-xs text-zinc-400">
              Cross-store competitor matrix, true landed out-of-pocket pricing (shipping + coupons), and pairwise condition verification.
            </p>
            <button
              type="button"
              onClick={handleFetchArbitrage}
              disabled={isLoadingArbitrage}
              className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-purple-500 to-indigo-600 hover:from-purple-400 hover:to-indigo-500 disabled:opacity-50 transition-all flex items-center gap-1.5 shadow-lg shadow-purple-500/20"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingArbitrage ? "animate-spin" : ""}`} />
              <span>{isLoadingArbitrage ? "Scanning Competitors..." : "Run Arbitrage Radar"}</span>
            </button>
          </div>

          {arbitrageError && (
            <div className="p-4 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400 mb-4 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{arbitrageError}</span>
            </div>
          )}

          {isLoadingArbitrage && (
            <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/5 text-center flex flex-col items-center justify-center gap-3">
              <RefreshCw className="w-6 h-6 text-purple-400 animate-spin" />
              <div className="text-xs text-zinc-400 font-medium">
                Concurrently scraping competitor stores & normalizing SKU equivalence...
              </div>
            </div>
          )}

          {!isLoadingArbitrage && arbitrageData && (
            <div className="space-y-4">
              {/* Arbitrage Hero Card */}
              <div className="p-5 rounded-2xl bg-gradient-to-br from-purple-500/10 via-indigo-500/5 to-transparent border border-purple-500/20 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-purple-500/20 text-purple-300 border border-purple-500/30">
                      {arbitrageData.arbitrage_summary.arbitrage_grade.replace(/_/g, " ")}
                    </span>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      arbitrageData.arbitrage_summary.condition_consistency === "CONSISTENT"
                        ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                        : "bg-amber-500/10 text-amber-400 border border-amber-500/20"
                    }`}>
                      {arbitrageData.arbitrage_summary.condition_consistency === "CONSISTENT" ? "Equal Condition" : "Mixed Conditions"}
                    </span>
                  </div>
                  <div className="text-lg font-bold text-white mt-1.5">
                    Best Value: <span className="capitalize text-purple-300">{arbitrageData.arbitrage_summary.best_store}</span>
                  </div>
                  <div className="text-xs text-zinc-400 mt-0.5">
                    Lowest Net Landed: <span className="text-white font-semibold">{formatPrice(arbitrageData.arbitrage_summary.lowest_net_landed_price)}</span> • Compared across {arbitrageData.arbitrage_summary.comparison_count} stores
                  </div>
                </div>

                <div className="text-left sm:text-right">
                  <div className="text-[11px] text-zinc-400 font-medium">Arbitrage Savings Spread</div>
                  <div className="text-2xl font-black text-purple-400">
                    {formatPrice(arbitrageData.arbitrage_summary.absolute_spread)}
                  </div>
                  <div className="text-xs text-purple-300/80 font-medium">
                    Save up to {arbitrageData.arbitrage_summary.percentage_spread}% vs Highest
                  </div>
                </div>
              </div>

              {/* Mismatch warnings if any */}
              {arbitrageData.arbitrage_summary.mismatch_warnings && arbitrageData.arbitrage_summary.mismatch_warnings.length > 0 && (
                <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-300 space-y-1">
                  <div className="flex items-center gap-1.5 font-bold">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                    <span>Variant & Condition Discrepancies Noted</span>
                  </div>
                  <ul className="list-disc list-inside space-y-0.5 text-[11px] text-amber-300/90 pl-1">
                    {arbitrageData.arbitrage_summary.mismatch_warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Competitor Matrix Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {arbitrageData.competitor_matrix.map((c, idx) => (
                  <div
                    key={idx}
                    className={`p-4 rounded-2xl border transition-all duration-200 flex flex-col justify-between ${
                      c.is_winner
                        ? "bg-purple-500/10 border-purple-500/40 shadow-lg shadow-purple-500/10"
                        : "bg-white/[0.02] border-white/5 hover:border-white/10"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-bold text-white capitalize">{c.store}</span>
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold bg-white/5 text-zinc-300 border border-white/10 uppercase">
                            {c.disambiguated?.condition || "NEW"}
                          </span>
                        </div>
                        {c.is_winner && (
                          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" />
                            Best Price
                          </span>
                        )}
                      </div>

                      <div className="text-xs text-zinc-400 line-clamp-1 mb-3" title={c.title}>
                        {c.title}
                      </div>

                      <div className="grid grid-cols-3 gap-2 py-2 px-3 rounded-xl bg-black/30 border border-white/5 mb-3 text-center">
                        <div>
                          <div className="text-[10px] text-zinc-500">Base Price</div>
                          <div className="text-xs font-semibold text-white mt-0.5">{formatPrice(c.base_price)}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">Shipping</div>
                          <div className="text-xs font-semibold text-zinc-300 mt-0.5">
                            {c.shipping_cost > 0 ? formatPrice(c.shipping_cost) : "FREE"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">Coupon</div>
                          <div className="text-xs font-semibold text-emerald-400 mt-0.5">
                            {c.coupon_discount > 0 ? `-${formatPrice(c.coupon_discount)}` : "—"}
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between pt-2 border-t border-white/5">
                      <div>
                        <div className="text-[10px] text-zinc-400">Net Landed Price</div>
                        <div className="text-base font-extrabold text-white">
                          {formatPrice(c.net_landed_price)}
                        </div>
                        {!c.is_winner && c.spread_vs_best > 0 && (
                          <div className="text-[10px] text-rose-400 font-medium">
                            +{formatPrice(c.spread_vs_best)} vs Best
                          </div>
                        )}
                      </div>

                      <a
                        href={c.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="px-3 py-1.5 rounded-xl text-xs font-semibold text-zinc-300 bg-white/5 hover:bg-white/10 hover:text-white border border-white/10 transition-colors inline-flex items-center gap-1"
                      >
                        <span>Visit Store</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
