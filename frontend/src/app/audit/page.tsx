"use client";

import React, { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import {
  AuditReport,
  fetchAuditReport,
  ScrapeHealthReport,
  fetchScrapeHealthReport,
  StoreDiagnostics,
  fetchStoreDiagnostics,
  StoreHealthMetric
} from "@/lib/api";
import {
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  XCircle,
  Database,
  Activity,
  Layers,
  Clock,
  Globe,
  Filter,
  Search,
  Check,
  ChevronRight,
  TrendingUp,
  AlertOctagon,
  Sparkles
} from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";
import { formatLocalDateTime } from "@/lib/dateUtils";

type AuditTab = "sql_audit" | "scrape_health" | "store_diagnostics";

export default function AuditPage() {
  const { currency } = useCurrency();
  const { themeConfig, animationStyle, playClickSound } = useSettings();
  
  const [activeTab, setActiveTab] = useState<AuditTab>("sql_audit");
  const [report, setReport] = useState<AuditReport | null>(null);
  const [scrapeHealth, setScrapeHealth] = useState<ScrapeHealthReport | null>(null);
  const [storeDiag, setStoreDiag] = useState<StoreDiagnostics | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  
  // Scrape health filters
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [tierFilter, setTierFilter] = useState<string>("ALL");

  const loadData = async () => {
    playClickSound();
    setIsLoading(true);
    try {
      const [auditData, healthData, diagData] = await Promise.all([
        fetchAuditReport(true).catch(() => null),
        fetchScrapeHealthReport(true).catch(() => null),
        fetchStoreDiagnostics().catch(() => null),
      ]);
      if (auditData) setReport(auditData);
      if (healthData) setScrapeHealth(healthData);
      if (diagData) setStoreDiag(diagData);
    } catch (e) {
      console.error("Audit load error:", e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- load once on mount; loadData is recreated every render.
  }, []);

  const springTransition =
    animationStyle === "playful"
      ? {
          type: "spring" as const,
          stiffness: themeConfig.springConfig.stiffness,
          damping: themeConfig.springConfig.damping,
          mass: themeConfig.springConfig.mass,
        }
      : animationStyle === "silky"
      ? { duration: 0.25, ease: [0.16, 1, 0.3, 1] as [number, number, number, number] }
      : { duration: 0.08 };

  // Filtered stores for Scrape Health Tab
  const filteredStores = (scrapeHealth?.stores || []).filter((s) => {
    const matchesSearch =
      s.store_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      s.domain.toLowerCase().includes(searchQuery.toLowerCase());
    
    const matchesStatus =
      statusFilter === "ALL" || s.health_status === statusFilter;

    const matchesTier =
      tierFilter === "ALL" || (s.tier || "").toUpperCase() === tierFilter.toUpperCase();

    return matchesSearch && matchesStatus && matchesTier;
  });

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 sm:py-12 selection:bg-emerald-500 selection:text-black">
        
        {/* Header Section */}
        <div className="mb-8 pb-6 border-b border-white/5 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>System health check</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              System Audit & Scraper Health
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-2 max-w-xl leading-relaxed">
              Checks of the saved data and of how well each store can be read. This page is for troubleshooting.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {/* Tab Switcher */}
            <div className="flex p-1 rounded-full bg-white/[0.04] border border-white/10 apple-glass">
              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  setActiveTab("sql_audit");
                }}
                className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold transition-all ${
                  activeTab === "sql_audit"
                    ? "bg-white text-zinc-950 shadow-md"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Database className="w-3.5 h-3.5" />
                <span>SQL Self-Audit</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  setActiveTab("scrape_health");
                }}
                className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold transition-all ${
                  activeTab === "scrape_health"
                    ? "bg-white text-zinc-950 shadow-md"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Activity className="w-3.5 h-3.5" />
                <span>Scraper Health Matrix</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  setActiveTab("store_diagnostics");
                }}
                className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold transition-all ${
                  activeTab === "store_diagnostics"
                    ? "bg-white text-zinc-950 shadow-md"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Globe className="w-3.5 h-3.5" />
                <span>Store Coverage</span>
              </button>
            </div>

            <motion.button
              whileHover={animationStyle === "reduced" ? {} : { scale: 1.05 }}
              whileTap={animationStyle === "reduced" ? {} : { scale: 0.95 }}
              transition={springTransition}
              onClick={loadData}
              className="apple-button apple-glass-pill flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-medium text-zinc-200 hover:text-white shadow-md"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? `animate-spin ${themeConfig.accentText}` : ""}`} />
              <span>Run the checks again</span>
            </motion.button>
          </div>
        </div>

        {isLoading ? (
          <div className="space-y-6">
            <div className="apple-glass h-32 rounded-3xl animate-pulse" />
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {[...Array(6)].map((_, i) => (
                <div key={i} className="apple-glass-card h-48 rounded-3xl animate-pulse" />
              ))}
            </div>
          </div>
        ) : activeTab === "store_diagnostics" ? (
          <div className="space-y-6">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
              {[
                { label: "Stores Known", val: storeDiag?.sweep?.stores_known ?? 0 },
                { label: "Stores Checked", val: storeDiag?.sweep?.stores_checked ?? 0 },
                { label: "Open Catalogs", val: storeDiag?.sweep?.with_catalog ?? 0 },
                { label: "Arrival Pages", val: storeDiag?.sweep?.stores_with_page ?? 0 },
                { label: "Walled Stores", val: storeDiag?.sweep?.stores_walled ?? 0 },
                { label: "Saved Items", val: storeDiag?.sweep?.products_saved ?? 0 },
              ].map((m) => (
                <div key={m.label} className="apple-glass-card rounded-2xl p-4 border border-white/5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">{m.label}</div>
                  <div className="mt-1 text-2xl font-bold text-white">{m.val}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                <h2 className="text-sm font-bold text-white mb-3">Learned Fetch Strategies ({storeDiag?.domain_strategies?.count ?? 0})</h2>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(storeDiag?.domain_strategies?.by_layer || {}).map(([layer, count]) => (
                    <span key={layer} className="rounded-full bg-white/[0.06] border border-white/10 px-3 py-1 text-xs text-zinc-200">
                      <span className="font-mono font-semibold">{layer}</span>: {count}
                    </span>
                  ))}
                  {Object.keys(storeDiag?.domain_strategies?.by_layer || {}).length === 0 && (
                    <span className="text-xs text-zinc-400">No domain strategies recorded yet.</span>
                  )}
                </div>
              </div>

              <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                <h2 className="text-sm font-bold text-white mb-3">Temporarily Banned / Walled Hosts ({storeDiag?.banned_hosts?.count ?? 0})</h2>
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {(storeDiag?.banned_hosts?.hosts || []).map((b) => (
                    <div key={b.host} className="flex items-center justify-between text-xs border-b border-white/5 pb-1.5">
                      <span className="font-mono text-zinc-200">{b.host}</span>
                      <span className="text-zinc-400 truncate max-w-[220px]">{b.reason || "blocked"}</span>
                    </div>
                  ))}
                  {(storeDiag?.banned_hosts?.hosts || []).length === 0 && (
                    <span className="text-xs text-zinc-400">No banned hosts recorded.</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        ) : activeTab === "scrape_health" ? (
          /* ─────────────────────────────────────────────────────────────────────────────
             TAB 2: SCRAPER HEALTH & FAILURE REASON MATRIX
             ───────────────────────────────────────────────────────────────────────────── */
          <div className="space-y-8">
            {/* KPI Overview Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="apple-glass-card rounded-3xl p-5 border border-white/5">
                <div className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Success Rate</span>
                </div>
                <div className="text-2xl sm:text-3xl font-black text-emerald-400 mt-2">
                  {scrapeHealth?.summary?.global_success_rate ?? 0}%
                </div>
                <div className="text-[11px] text-zinc-500 mt-1">
                  {scrapeHealth?.summary?.global_total_success ?? 0} / {scrapeHealth?.summary?.global_total_attempts ?? 0} attempts
                </div>
              </div>

              <div className="apple-glass-card rounded-3xl p-5 border border-white/5">
                <div className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Healthy Stores</span>
                </div>
                <div className="text-2xl sm:text-3xl font-black text-white mt-2">
                  {scrapeHealth?.summary?.healthy_stores ?? 0}
                </div>
                <div className="text-[11px] text-emerald-400 mt-1">
                  &gt;= 70% probe reliability
                </div>
              </div>

              <div className="apple-glass-card rounded-3xl p-5 border border-white/5">
                <div className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                  <span>Degraded Stores</span>
                </div>
                <div className="text-2xl sm:text-3xl font-black text-amber-400 mt-2">
                  {scrapeHealth?.summary?.degraded_stores ?? 0}
                </div>
                <div className="text-[11px] text-zinc-500 mt-1">
                  Intermittent anti-bot / rate-limit
                </div>
              </div>

              <div className="apple-glass-card rounded-3xl p-5 border border-white/5">
                <div className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-zinc-400" />
                  <span>Never Attempted</span>
                </div>
                <div className="text-2xl sm:text-3xl font-black text-zinc-400 mt-2">
                  {scrapeHealth?.summary?.never_attempted_stores ?? 0}
                </div>
                <div className="text-[11px] text-zinc-500 mt-1">
                  Awaiting first product ingest
                </div>
              </div>
            </div>

            {/* Filters Bar */}
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4 p-4 rounded-2xl apple-glass border border-white/5">
              <div className="relative flex-1 max-w-md">
                <Search className="w-4 h-4 text-zinc-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search store name or domain (e.g. amazon.com, bestbuy.com)..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-10 pr-4 py-2 rounded-xl bg-white/[0.04] border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-cyan-400 transition-colors"
                />
              </div>

              <div className="flex items-center gap-3">
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  aria-label="Filter stores by health status"
                  className="px-3 py-2 rounded-xl bg-white/[0.04] border border-white/10 text-xs text-zinc-300 focus:outline-none focus:border-cyan-400"
                >
                  <option value="ALL">All Health Statuses</option>
                  <option value="HEALTHY">Healthy (&gt;= 70%)</option>
                  <option value="DEGRADED">Degraded</option>
                  <option value="CRITICAL_FAIL">Needs attention</option>
                  <option value="NEVER_ATTEMPTED">Never Attempted</option>
                </select>

                <select
                  value={tierFilter}
                  onChange={(e) => setTierFilter(e.target.value)}
                  aria-label="Filter stores by coverage tier"
                  className="px-3 py-2 rounded-xl bg-white/[0.04] border border-white/10 text-xs text-zinc-300 focus:outline-none focus:border-cyan-400"
                >
                  <option value="ALL">All Coverage Tiers</option>
                  <option value="TIER_A">Tier 1 (Flagship)</option>
                  <option value="TIER_B">Tier 2 (Specialty / D2C)</option>
                  <option value="TIER_C">Tier 3 (Catalog)</option>
                </select>
              </div>
            </div>

            {/* Store Health Table */}
            <div className="apple-glass rounded-3xl overflow-hidden border border-white/10 shadow-2xl">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-white/[0.02] text-[11px] font-semibold uppercase tracking-wider text-zinc-400 border-b border-white/5">
                      <th className="py-4 px-6">Store & Domain</th>
                      <th className="py-4 px-6">Tier</th>
                      <th className="py-4 px-6">Health Status</th>
                      <th className="py-4 px-6">Success Rate</th>
                      <th className="py-4 px-6">Winning Gateway</th>
                      <th className="py-4 px-6">Common Failure Reason</th>
                      <th className="py-4 px-6">Last Success</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5 text-xs">
                    {filteredStores.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="py-12 text-center text-zinc-500">
                          No store telemetry records match the current search or filters.
                        </td>
                      </tr>
                    ) : (
                      filteredStores.map((store) => {
                        const statusColors: Record<string, string> = {
                          HEALTHY: "bg-emerald-500/10 text-emerald-300 border-emerald-500/20",
                          DEGRADED: "bg-amber-500/10 text-amber-300 border-amber-500/20",
                          CRITICAL_FAIL: "bg-rose-500/10 text-rose-300 border-rose-500/20",
                          NEVER_ATTEMPTED: "bg-zinc-500/10 text-zinc-400 border-zinc-500/20",
                        };

                        const winningSelectors = Object.entries(store.winning_selectors || {});
                        const primarySelector = winningSelectors.length > 0
                          ? winningSelectors.sort((a, b) => b[1] - a[1])[0][0]
                          : store.last_layer || "—";

                        return (
                          <tr key={store.store_id} className="hover:bg-white/[0.02] transition-colors">
                            <td className="py-4 px-6">
                              <div className="font-bold text-white">{store.store_name}</div>
                              <div className="text-[11px] font-mono text-zinc-500 flex items-center gap-1 mt-0.5">
                                <Globe className="w-3 h-3 text-zinc-600" />
                                <span>{store.domain}</span>
                              </div>
                              {(store.selector_drift_events ?? 0) > 0 && (
                                <div className="text-[11px] text-amber-300 mt-1" title="Scrapes succeeded, but the selector that read the price last time no longer matched">
                                  Selector drift: {store.selector_drift_events} event{store.selector_drift_events === 1 ? "" : "s"} ({store.selector_drift_rate_pct}% of successes)
                                </div>
                              )}
                              {store.needs_attention && (
                                <div className="text-[11px] text-rose-300 mt-0.5">Needs attention</div>
                              )}
                            </td>

                            <td className="py-4 px-6">
                              <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-white/5 border border-white/10 text-zinc-300 font-mono">
                                {(store.tier || "Tier B").replace("_", " ")}
                              </span>
                            </td>

                            <td className="py-4 px-6">
                              <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold border ${statusColors[store.health_status] || statusColors.NEVER_ATTEMPTED}`}>
                                {store.health_status === "HEALTHY" && <CheckCircle2 className="w-3 h-3" />}
                                {store.health_status === "DEGRADED" && <AlertTriangle className="w-3 h-3" />}
                                {store.health_status === "CRITICAL_FAIL" && <XCircle className="w-3 h-3" />}
                                {store.health_status === "NEVER_ATTEMPTED" && <Clock className="w-3 h-3" />}
                                <span>{store.health_status.replace("_", " ")}</span>
                              </span>
                            </td>

                            <td className="py-4 px-6">
                              <div className="flex items-center gap-3">
                                <div className="flex-1 w-24 bg-white/5 h-2 rounded-full overflow-hidden">
                                  <div
                                    className={`h-full rounded-full ${
                                      store.success_rate >= 70
                                        ? "bg-emerald-400"
                                        : store.success_rate > 0
                                        ? "bg-amber-400"
                                        : "bg-zinc-700"
                                    }`}
                                    style={{ width: `${Math.max(store.success_rate, 4)}%` }}
                                  />
                                </div>
                                <span className="font-mono font-bold text-zinc-200">
                                  {store.success_rate}%
                                </span>
                              </div>
                              <div className="text-[11px] text-zinc-500 font-mono mt-0.5">
                                {store.successes} / {store.total_attempts} attempts
                              </div>
                            </td>

                            <td className="py-4 px-6">
                              <span className="font-mono text-[11px] text-cyan-300 bg-cyan-500/10 border border-cyan-500/20 px-2 py-0.5 rounded-md truncate max-w-[180px] inline-block" title={primarySelector}>
                                {primarySelector}
                              </span>
                            </td>

                            <td className="py-4 px-6">
                              {store.most_common_failure ? (
                                <span className="text-[11px] text-rose-300 font-mono bg-rose-500/10 border border-rose-500/20 px-2 py-0.5 rounded-md truncate max-w-[200px] inline-block" title={store.most_common_failure}>
                                  {store.most_common_failure}
                                </span>
                              ) : (
                                <span className="text-zinc-600 text-[11px]">None (Zero Failures)</span>
                              )}
                            </td>

                            <td className="py-4 px-6 text-zinc-400 font-mono text-[11px]">
                              {store.last_success_at
                                ? formatLocalDateTime(store.last_success_at)
                                : "—"}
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
        ) : (
          /* ─────────────────────────────────────────────────────────────────────────────
             TAB 1: 8-CHECK SQL DATABASE SELF-AUDIT
             ───────────────────────────────────────────────────────────────────────────── */
          report && (() => {
            const unmergedCount = report.unmerged_products?.length || 0;
            const currencyMismatchCount = report.currency_mismatches?.length || 0;
            const guardrailCount = report.guardrail_issues?.length || 0;
            const duplicateDomainCount = report.duplicate_domains?.length || 0;
            const zeroPriceCount = report.zero_price_issues?.length || 0;
            const outlierCount = report.price_outliers?.length || 0;
            const totalIssues = unmergedCount + currencyMismatchCount + guardrailCount + duplicateDomainCount + zeroPriceCount + outlierCount;
            const ratingCoveragePct = Math.round(100 - (report.rating_coverage?.missing_rating_pct || 0));

            return (
              <div className="space-y-8">
                {/* Health Status Banner */}
                <motion.div
                  whileHover={animationStyle === "reduced" ? {} : { scale: 1.01 }}
                  transition={springTransition}
                  className={`apple-glass-card rounded-3xl p-6 sm:p-8 border ${
                    report.status?.toUpperCase() === "PASS"
                      ? "border-emerald-500/30 bg-emerald-500/[0.03]"
                      : "border-amber-500/30 bg-amber-500/[0.03]"
                  } shadow-2xl relative overflow-hidden`}
                >
                  <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 relative z-10">
                    <div className="flex items-center gap-4">
                      <div className={`w-12 h-12 rounded-2xl flex items-center justify-center ${
                        report.status?.toUpperCase() === "PASS" ? "bg-emerald-500/20 text-emerald-400" : "bg-amber-500/20 text-amber-400"
                      }`}>
                        {report.status?.toUpperCase() === "PASS" ? (
                          <CheckCircle2 className="w-6 h-6 stroke-[2.5]" />
                        ) : (
                          <AlertTriangle className="w-6 h-6 stroke-[2.5]" />
                        )}
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-lg font-bold text-white tracking-tight">Result:</span>
                          <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold uppercase ${
                            report.status?.toUpperCase() === "PASS" ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"
                          }`}>
                            {report.status?.toUpperCase() === "PASS" ? "All checks passed" : "Some checks need attention"}
                          </span>
                        </div>
                        <p className="text-xs text-zinc-400 mt-1">
                          The saved data was checked against 8 consistency rules.
                        </p>
                      </div>
                    </div>

                    <div className="text-left sm:text-right">
                      <div className="text-2xl sm:text-3xl font-black text-white tracking-tight">
                        {totalIssues}
                      </div>
                      <div className="text-xs text-zinc-400">Total Integrity Flags</div>
                    </div>
                  </div>
                </motion.div>

                {/* 8-Check Diagnostic Grid */}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                  {/* 1. Unmerged Products */}
                  <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                    <div className="flex items-center justify-between mb-4">
                      <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider">Unmerged Products</span>
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        unmergedCount === 0 ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"
                      }`}>
                        {unmergedCount === 0 ? "PASSED" : `${unmergedCount} FLAGS`}
                      </span>
                    </div>
                    <div className="text-2xl font-bold text-white">{unmergedCount}</div>
                    <p className="text-[11px] text-zinc-500 mt-2">
                      Duplicate products exceeding fuzzy token similarity threshold.
                    </p>
                  </div>

                  {/* 2. Currency Mismatches */}
                  <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                    <div className="flex items-center justify-between mb-4">
                      <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider">Currency Integrity</span>
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        currencyMismatchCount === 0 ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"
                      }`}>
                        {currencyMismatchCount === 0 ? "PASSED" : `${currencyMismatchCount} FLAGS`}
                      </span>
                    </div>
                    <div className="text-2xl font-bold text-white">{currencyMismatchCount}</div>
                    <p className="text-[11px] text-zinc-500 mt-2">
                      StoreProduct vs PriceHistory ISO currency discrepancies.
                    </p>
                  </div>

                  {/* 3. Rating Coverage */}
                  <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                    <div className="flex items-center justify-between mb-4">
                      <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider">Rating Coverage</span>
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-cyan-500/20 text-cyan-300">
                        {ratingCoveragePct}%
                      </span>
                    </div>
                    <div className="text-2xl font-bold text-white">{ratingCoveragePct}%</div>
                    <p className="text-[11px] text-zinc-500 mt-2">
                      Verified listings carrying real retailer review ratings.
                    </p>
                  </div>

                  {/* 4. Guardrail Violations */}
                  <div className="apple-glass-card rounded-3xl p-6 border border-white/5">
                    <div className="flex items-center justify-between mb-4">
                      <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wider">AST Guardrails</span>
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        guardrailCount === 0 ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"
                      }`}>
                        {guardrailCount === 0 ? "ZERO LEAKS" : `${guardrailCount} VIOLATIONS`}
                      </span>
                    </div>
                    <div className="text-2xl font-bold text-white">{guardrailCount}</div>
                    <p className="text-[11px] text-zinc-500 mt-2">
                      Forbidden mock constants or synthetic fallbacks in live database.
                    </p>
                  </div>
                </div>
              </div>
            );
          })()
        )}
      </main>
    </IOSPageTransition>
  );
}
