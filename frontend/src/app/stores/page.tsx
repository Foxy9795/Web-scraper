"use client";

import React, { useState, useEffect, useMemo } from "react";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { StoreItem, fetchStores } from "@/lib/api";
import { Store as StoreIcon, CheckCircle2, AlertCircle, HelpCircle, Globe2, Search, ExternalLink, Filter } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

export default function StoresPage() {
  const { currency } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();
  const [stores, setStores] = useState<StoreItem[]>([]);
  const [selectedCountry, setSelectedCountry] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTier, setSelectedTier] = useState("ALL");
  const [isLoading, setIsLoading] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 30;

  useEffect(() => {
    setIsLoading(true);
    fetchStores(selectedCountry)
      .then((res) => {
        setStores(res.stores);
        setCurrentPage(1);
      })
      .catch((e) => console.error(e))
      .finally(() => setIsLoading(false));
  }, [selectedCountry]);

  const filteredStores = useMemo(() => {
    return stores.filter((s) => {
      const matchSearch =
        searchQuery.trim() === "" ||
        s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        s.domain.toLowerCase().includes(searchQuery.toLowerCase());
      const matchTier =
        selectedTier === "ALL" || s.tier.toLowerCase() === selectedTier.toLowerCase();
      return matchSearch && matchTier;
    });
  }, [stores, searchQuery, selectedTier]);

  const totalPages = Math.ceil(filteredStores.length / itemsPerPage);
  const paginatedStores = useMemo(() => {
    const start = (currentPage - 1) * itemsPerPage;
    return filteredStores.slice(start, start + itemsPerPage);
  }, [filteredStores, currentPage]);

  const getStatusBadge = (status: string, verifiedCount: number) => {
    switch (status.toLowerCase()) {
      case "supported":
        return (
          <span className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>SUPPORTED ({verifiedCount}+ verified)</span>
          </span>
        );
      case "experimental":
        return (
          <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-300 border border-amber-500/20">
            <AlertCircle className="w-3.5 h-3.5 text-amber-400" />
            <span>EXPERIMENTAL</span>
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold bg-zinc-700/10 text-zinc-400 border border-zinc-700/20">
            <HelpCircle className="w-3.5 h-3.5" />
            <span>REGISTERED</span>
          </span>
        );
    }
  };

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 sm:py-12 selection:bg-emerald-500 selection:text-black">
        
        {/* Header */}
        <div className="mb-8 pb-6 border-b border-white/5 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <Globe2 className="w-3.5 h-3.5" />
              <span>850+ Verified Global Retailer Registry</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Retailer Directory
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-2 max-w-xl leading-relaxed">
              Target list tracking 850+ US, Indian, European, and Global enterprise stores with live multi-layer verification status.
            </p>
          </div>

          {/* Region Pills */}
          <div className="flex items-center gap-1.5 p-1 bg-black/20 rounded-full border border-white/5">
            {["ALL", "US", "IN", "GLOBAL"].map((c) => (
              <button
                key={c}
                type="button"
                aria-label={`Filter stores by region ${c}`}
                onClick={() => {
                  playClickSound();
                  setSelectedCountry(c);
                }}
                className={`apple-button px-4 py-1.5 rounded-full text-xs font-medium transition-all duration-200 ${
                  selectedCountry === c
                    ? `${themeConfig.pillActiveBg} font-semibold shadow-lg`
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                {c === "ALL" ? "All Regions" : c === "US" ? "United States" : c === "IN" ? "India" : "Global"}
              </button>
            ))}
          </div>
        </div>

        {/* Search & Filter Controls */}
        <div className="mb-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search 850+ stores or domains..."
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              className="w-full pl-10 pr-4 py-2 rounded-2xl bg-white/[0.04] border border-white/10 text-white text-xs placeholder-zinc-500 focus:outline-none focus:border-emerald-500/50 transition-all"
            />
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto justify-between sm:justify-end">
            <span className="text-xs text-zinc-500 font-mono">
              Showing {filteredStores.length} stores
            </span>
            <div className="flex items-center gap-1 bg-white/[0.02] p-1 rounded-xl border border-white/5 text-xs">
              <button
                type="button"
                aria-label="Filter by all store tiers"
                onClick={() => setSelectedTier("ALL")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all ${
                  selectedTier === "ALL" ? "bg-white/10 text-white" : "text-zinc-400"
                }`}
              >
                All Tiers
              </button>
              <button
                type="button"
                aria-label="Filter by Tier A major stores"
                onClick={() => setSelectedTier("tier_a")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all ${
                  selectedTier === "tier_a" ? "bg-emerald-500/20 text-emerald-300" : "text-zinc-400"
                }`}
              >
                Tier A (Major)
              </button>
              <button
                type="button"
                aria-label="Filter by Tier B specialty stores"
                onClick={() => setSelectedTier("tier_b")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all ${
                  selectedTier === "tier_b" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400"
                }`}
              >
                Tier B (Specialty)
              </button>
            </div>
          </div>
        </div>

        {/* Store Table */}
        {isLoading ? (
          <div className="space-y-3">
            {[...Array(8)].map((_, i) => (
              <div key={i} className="apple-glass-card h-14 rounded-2xl animate-pulse" />
            ))}
          </div>
        ) : (
          <div className="apple-glass rounded-3xl overflow-hidden border border-white/10 shadow-2xl">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-white/[0.02] text-[11px] font-semibold uppercase tracking-wider text-zinc-400 border-b border-white/5">
                    <th className="py-3.5 px-6">Store Name</th>
                    <th className="py-3.5 px-6">Domain</th>
                    <th className="py-3.5 px-6">Region</th>
                    <th className="py-3.5 px-6">Trust Tier</th>
                    <th className="py-3.5 px-6">Verification Lifecycle</th>
                    <th className="py-3.5 px-6 text-right">Tracked Listings</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 text-xs">
                  {paginatedStores.map((store) => (
                    <tr key={store.id} className="hover:bg-white/[0.03] transition-colors group">
                      <td className="py-3.5 px-6 font-medium text-white flex items-center gap-2.5">
                        <StoreIcon className={`w-4 h-4 ${themeConfig.accentText}`} />
                        <span>{store.name}</span>
                      </td>
                      <td className="py-3.5 px-6 text-zinc-400 font-mono text-[11px]">
                        <a
                          href={`https://${store.domain}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="hover:text-emerald-400 inline-flex items-center gap-1 transition-colors"
                        >
                          {store.domain}
                          <ExternalLink className="w-2.5 h-2.5 opacity-0 group-hover:opacity-100 transition-opacity" />
                        </a>
                      </td>
                      <td className="py-3.5 px-6">
                        <span className="apple-glass-pill px-2.5 py-0.5 rounded-full text-[10px] font-semibold text-zinc-300">
                          {store.country}
                        </span>
                      </td>
                      <td className="py-3.5 px-6 uppercase font-mono text-[11px] text-zinc-400">
                        {store.tier}
                      </td>
                      <td className="py-3.5 px-6">
                        {getStatusBadge(store.status, store.verified_product_count)}
                      </td>
                      <td className={`py-3.5 px-6 text-right font-mono font-bold ${themeConfig.accentText}`}>
                        {store.active_listings}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Controls */}
            {totalPages > 1 && (
              <div className="py-4 px-6 bg-white/[0.01] border-t border-white/5 flex items-center justify-between">
                <span className="text-xs text-zinc-500 font-mono">
                  Page {currentPage} of {totalPages} ({filteredStores.length} stores)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    disabled={currentPage === 1}
                    className="px-3 py-1 rounded-xl bg-white/[0.05] text-xs font-medium text-zinc-300 disabled:opacity-30 hover:bg-white/10 transition-all"
                  >
                    Previous
                  </button>
                  <button
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    disabled={currentPage === totalPages}
                    className="px-3 py-1 rounded-xl bg-white/[0.05] text-xs font-medium text-zinc-300 disabled:opacity-30 hover:bg-white/10 transition-all"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </main>
    </IOSPageTransition>
  );
}
