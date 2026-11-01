"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { StoreItem, fetchStores } from "@/lib/api";
import {
  Store as StoreIcon,
  CheckCircle2,
  AlertCircle,
  HelpCircle,
  Globe2,
  Search,
  ExternalLink,
  ShieldCheck,
  Activity,
  Layers,
  Zap,
  ArrowUpRight
} from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

export default function StoresPage() {
  const { playClickSound } = useSettings();
  const [stores, setStores] = useState<StoreItem[]>([]);
  const [summary, setSummary] = useState<{
    total: number;
    passed: number;
    failed: number;
    untested: number;
    pass_rate_pct: number;
  } | null>(null);
  const [globalStoreCount, setGlobalStoreCount] = useState<number | null>(null);
  const [selectedCountry, setSelectedCountry] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTier, setSelectedTier] = useState("ALL");
  const [isLoading, setIsLoading] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 32;

  useEffect(() => {
    setIsLoading(true);
    fetchStores(selectedCountry, "ALL", "ALL")
      .then((res) => {
        setStores(res.stores);
        if (res.summary) setSummary(res.summary);
        if (selectedCountry === "ALL" && res.summary?.total != null) setGlobalStoreCount(res.summary.total);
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
        s.domain.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (s.last_test_layer || "").toLowerCase().includes(searchQuery.toLowerCase());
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

  const countryRegions = [
    { code: "ALL", label: `Global (All ${globalStoreCount ?? "…"})` },
    { code: "US", label: "United States" },
    { code: "IN", label: "India" },
    { code: "UK", label: "United Kingdom" },
    { code: "EU", label: "Europe" },
    { code: "JP", label: "Japan" },
    { code: "CA", label: "Canada" },
    { code: "AU", label: "Australia" },
    { code: "OTHER", label: "Rest of world" },
  ];
  const totalActive = stores.reduce((n, s) => n + (s.active_listings || 0), 0);

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-7xl 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 selection:bg-emerald-500 selection:text-black">
        
        {/* Header */}
        <div className="mb-8 pb-6 border-b border-white/[0.08] flex flex-col md:flex-row items-start md:items-end justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-mono font-medium bg-emerald-500/10 text-emerald-300 border border-emerald-500/25 mb-3">
              <Globe2 className="w-3.5 h-3.5 text-emerald-400" />
              <span>{globalStoreCount ?? summary?.total ?? stores.length} stores on the list</span>
            </div>
            <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight">
              Global Retailer Radar
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-1 max-w-2xl leading-relaxed">
              The stores PriceHound knows about, across the US, UK, EU, India, Japan, Canada and Australia. Whether each can be read is shown below.
            </p>
          </div>

          {/* Region Tabs */}
          <div className="flex flex-wrap items-center gap-1.5 p-1 bg-[#121215] rounded-xl border border-white/[0.08]">
            {countryRegions.map((r) => (
              <button
                key={r.code}
                type="button"
                onClick={() => {
                  playClickSound();
                  setSelectedCountry(r.code);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                  selectedCountry === r.code
                    ? "bg-white text-black font-bold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>

        {/* Diagnostic Telemetry KPI Cards */}
        <div className="mb-6 grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-4 rounded-xl bg-[#121215] border border-white/[0.08] flex items-center gap-3">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400">
              <Globe2 className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] font-mono text-zinc-400">Stores on the list</p>
              <p className="text-lg font-bold text-white font-mono">{summary?.total ?? stores.length}</p>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#121215] border border-emerald-500/30 flex items-center gap-3">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] font-mono text-emerald-300">Passing, of the stores tested</p>
              <p className="text-lg font-bold text-emerald-400 font-mono">
                {summary?.passed ?? 0} <span className="text-xs text-emerald-500/80">of {(summary?.passed ?? 0) + (summary?.failed ?? 0)} tested ({summary?.pass_rate_pct ?? 0}%)</span>
              </p>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#121215] border border-white/[0.08] flex items-center gap-3">
            <div className="p-2 rounded-lg bg-cyan-500/10 text-cyan-400">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] font-mono text-zinc-400">Tracked listings in stock</p>
              <p className="text-lg font-bold text-white font-mono">{totalActive} in stock</p>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#121215] border border-white/[0.08] flex items-center gap-3">
            <div className="p-2 rounded-lg bg-indigo-500/10 text-indigo-400">
              <Zap className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] font-mono text-zinc-400">Not tested yet</p>
              <p className="text-lg font-bold text-indigo-300 font-mono">{summary?.untested ?? 0}</p>
            </div>
          </div>
        </div>

        {/* Search & Filter Controls */}
        <div className="mb-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder={`Search ${globalStoreCount ?? summary?.total ?? stores.length}+ stores, domains, or layers...`}
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              className="w-full pl-10 pr-4 py-2 rounded-xl bg-[#121215] border border-white/[0.08] text-white text-xs placeholder-zinc-500 focus:outline-none focus:border-emerald-500 transition-colors"
            />
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs font-mono text-zinc-400">
              Showing {filteredStores.length} stores
            </span>
          </div>
        </div>

        {/* Stores Grid */}
        {isLoading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {[...Array(itemsPerPage)].map((_, i) => (      // as many placeholders as the page will show, each as tall as a real store card
              <div key={i} className="h-[108px] rounded-xl bg-[#121215] border border-white/[0.06] animate-pulse p-4" />
            ))}
          </div>
        ) : paginatedStores.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {paginatedStores.map((store) => (
              <div
                key={store.id}
                className="p-4 rounded-xl bg-[#121215] border border-white/[0.08] hover:border-emerald-500/40 transition-all flex flex-col justify-between group shadow-sm hover:shadow-lg"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div>
                      <h3 className="font-bold text-white text-sm group-hover:text-emerald-300 transition-colors">
                        {store.name}
                      </h3>
                      <a
                        href={`https://${store.domain}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[11px] font-mono text-zinc-400 hover:text-white flex items-center gap-1 transition-colors"
                      >
                        <span>{store.domain}</span>
                        <ExternalLink className="w-2.5 h-2.5 opacity-60" />
                      </a>
                    </div>

                    <span className={`px-2 py-0.5 rounded text-[11px] font-mono font-bold border whitespace-nowrap ${
                      store.last_test_success === true
                        ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                        : store.last_test_success === false
                          ? "bg-red-500/10 text-red-400 border-red-500/20"
                          : "bg-zinc-500/10 text-zinc-400 border-zinc-500/20"
                    }`}>
                      {store.last_test_success === true ? "READS OK" : store.last_test_success === false ? "FAILED" : "NOT TESTED"}
                    </span>
                  </div>
                </div>

                <div className="pt-3 border-t border-white/[0.04] flex items-center justify-between text-[11px] font-mono text-zinc-400">
                  <span>{store.region || store.country || "Global"}</span>
                  <span className={store.active_listings > 0 ? "text-emerald-400 font-semibold" : "text-zinc-500"}>{store.active_listings > 0 ? `${store.active_listings} active item${store.active_listings > 1 ? "s" : ""}` : "none tracked"}</span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-12 text-center rounded-2xl bg-[#121215] border border-white/[0.08] max-w-md mx-auto my-8">
            <StoreIcon className="w-10 h-10 text-zinc-600 mx-auto mb-3" />
            <p className="text-sm font-bold text-white">No stores match your search</p>
            <p className="text-xs text-zinc-400 mt-1">Try another keyword or reset the region filter.</p>
          </div>
        )}

        {/* Pagination Controls */}
        {totalPages > 1 && (
          <div className="mt-8 flex items-center justify-center gap-2">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => {
                playClickSound();
                setCurrentPage((p) => Math.max(1, p - 1));
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#121215] border border-white/[0.08] text-zinc-300 hover:text-white disabled:opacity-30 cursor-pointer"
            >
              Previous
            </button>
            <span className="text-xs font-mono text-zinc-400 px-3">
              Page {currentPage} of {totalPages}
            </span>
            <button
              type="button"
              disabled={currentPage === totalPages}
              onClick={() => {
                playClickSound();
                setCurrentPage((p) => Math.min(totalPages, p + 1));
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#121215] border border-white/[0.08] text-zinc-300 hover:text-white disabled:opacity-30 cursor-pointer"
            >
              Next
            </button>
          </div>
        )}
      </main>
    </IOSPageTransition>
  );
}
