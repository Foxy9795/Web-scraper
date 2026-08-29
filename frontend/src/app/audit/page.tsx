"use client";

import React, { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { AuditReport, fetchAuditReport } from "@/lib/api";
import {
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  XCircle,
  Database,
  Sparkles
} from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

export default function AuditPage() {
  const { currency } = useCurrency();
  const { themeConfig, animationStyle, playClickSound } = useSettings();
  const [report, setReport] = useState<AuditReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const loadAudit = async () => {
    playClickSound();
    setIsLoading(true);
    try {
      const data = await fetchAuditReport();
      setReport(data);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadAudit();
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

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 sm:py-12 selection:bg-emerald-500 selection:text-black">
        
        {/* Header Section */}
        <div className="mb-10 pb-8 border-b border-white/5 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Autonomous Self-Audit Protocol</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              8-Check SQL Self-Audit Engine
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-2 max-w-xl leading-relaxed">
              Automated database telemetry monitoring data provenance, duplicate listings, currency consistency, and AST guardrails.
            </p>
          </div>

          <motion.button
            whileHover={animationStyle === "reduced" ? {} : { scale: 1.05 }}
            whileTap={animationStyle === "reduced" ? {} : { scale: 0.95 }}
            transition={springTransition}
            onClick={loadAudit}
            className="apple-button apple-glass-pill flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-medium text-zinc-200 hover:text-white shadow-md"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? `animate-spin ${themeConfig.accentText}` : ""}`} />
            <span>Run Full Audit</span>
          </motion.button>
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
        ) : report ? (
          <div className="space-y-8">
            
            {/* Health Status Banner */}
            <motion.div
              whileHover={animationStyle === "reduced" ? {} : { scale: 1.01 }}
              transition={springTransition}
              className={`apple-glass rounded-3xl p-6 sm:p-8 border flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6 shadow-2xl ${
                report.is_healthy
                  ? report.status === "pass"
                    ? `${themeConfig.accentBorder} ${themeConfig.accentBg}`
                    : "border-zinc-700 bg-zinc-900/80 text-zinc-200"
                  : "border-rose-500/30 bg-rose-500/10 text-rose-300"
              }`}
            >
              <div className="flex items-center gap-4">
                <div
                  className={`w-12 h-12 rounded-2xl flex items-center justify-center ${
                    report.is_healthy
                      ? report.status === "pass"
                        ? `${themeConfig.pillActiveBg}`
                        : "bg-zinc-800 text-white"
                      : "bg-rose-500 text-white"
                  }`}
                >
                  {report.is_healthy ? (
                    <CheckCircle2 className="w-6 h-6 stroke-[2.5]" />
                  ) : (
                    <AlertTriangle className="w-6 h-6 stroke-[2.5]" />
                  )}
                </div>
                <div>
                  <h2 className="text-xl font-bold text-white tracking-tight">
                    {report.is_healthy
                      ? report.status === "pass"
                        ? "All 8 SQL Audit Checks Passing"
                        : "System Verified & Healthy (Review Items Flagged)"
                      : "Audit Integrity Warnings Detected"}
                  </h2>
                  <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                    {report.is_healthy
                      ? "Zero currency mismatches, zero forbidden fallback constants, 0 duplicate domains, verified authentic provenance."
                      : "Critical database integrity checks require review."}
                  </p>
                </div>
              </div>
            </motion.div>

            {/* 8-Check Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
              
              {/* Check 1: Data Provenance */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 1
                    </span>
                    <span className={`text-xs font-semibold ${themeConfig.accentText}`}>
                      {report.provenance_issues.live_scraped_count} Live Scraped
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Data Provenance</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Ensures every price point has verified live provenance without fake overrides.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs space-y-1 font-mono border border-white/5">
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Live Scraped:</span>
                    <span className={`${themeConfig.accentText} font-bold`}>{report.provenance_issues.live_scraped_count}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Manual Overrides:</span>
                    <span className="text-amber-400 font-bold">{report.provenance_issues.manual_overrides?.length || 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Unavailable Gaps:</span>
                    <span className="text-zinc-400 font-bold">{report.provenance_issues.unavailable_listings?.length || 0}</span>
                  </div>
                </div>
              </motion.div>

              {/* Check 2: Guardrail Fallbacks */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 2
                    </span>
                    <span className={`text-xs font-semibold ${report.guardrail_issues.length === 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {report.guardrail_issues.length === 0 ? "PASSED" : "VIOLATION"}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Guardrail Fallbacks</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Guarantees zero $299.99/$349.99 fake price constants or stock photo signatures.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Violations Found:</span>
                  <span className={`${report.guardrail_issues.length === 0 ? "text-emerald-400" : "text-rose-400"} font-bold`}>
                    {report.guardrail_issues.length}
                  </span>
                </div>
              </motion.div>

              {/* Check 3: Currency Consistency */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 3
                    </span>
                    <span className={`text-xs font-semibold ${report.currency_mismatches.length === 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {report.currency_mismatches.length === 0 ? "PASSED" : "VIOLATION"}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Currency Consistency</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Ensures StoreProduct listings strictly match PriceHistory currency definitions.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Mismatches:</span>
                  <span className={`${report.currency_mismatches.length === 0 ? "text-emerald-400" : "text-rose-400"} font-bold`}>
                    {report.currency_mismatches.length}
                  </span>
                </div>
              </motion.div>

              {/* Check 4: Unmerged Duplicates */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 4
                    </span>
                    <span className={`text-xs font-semibold ${report.unmerged_products.length === 0 ? "text-emerald-400" : "text-amber-400"}`}>
                      {report.unmerged_products.length === 0 ? "PASSED" : `${report.unmerged_products.length} REVIEW`}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Unmerged Duplicates</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Token similarity scanner detects unmerged products across stores with similarity &gt;= 0.85.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Potential Duplicates:</span>
                  <span className="text-amber-400 font-bold">{report.unmerged_products.length}</span>
                </div>
              </motion.div>

              {/* Check 5: Price Outliers */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 5
                    </span>
                    <span className={`text-xs font-semibold ${report.price_outliers.length === 0 ? "text-emerald-400" : "text-amber-400"}`}>
                      {report.price_outliers.length === 0 ? "PASSED" : `${report.price_outliers.length} NOTED`}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Price Outliers</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Detects listings with prices deviating &gt;3.5x or &lt;0.25x from median product price.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Outlier Listings:</span>
                  <span className="text-amber-400 font-bold">{report.price_outliers.length}</span>
                </div>
              </motion.div>

              {/* Check 6: Rating Coverage */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 6
                    </span>
                    <span className={`text-xs font-semibold ${themeConfig.accentText}`}>
                      {Math.max(0, 100 - (report.rating_coverage?.missing_rating_pct || 0))}%
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Rating Coverage</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Audits percentage of active store listings with scraped customer review ratings.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs space-y-1 font-mono border border-white/5">
                  <div className="flex justify-between">
                    <span className="text-zinc-400">With Ratings:</span>
                    <span className={`${themeConfig.accentText} font-bold`}>{report.rating_coverage?.with_ratings || 0}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Missing Rating %:</span>
                    <span className="text-zinc-300 font-bold">{report.rating_coverage?.missing_rating_pct || 0}%</span>
                  </div>
                </div>
              </motion.div>

              {/* Check 7: Duplicate Store Domains */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 7
                    </span>
                    <span className={`text-xs font-semibold ${report.duplicate_domains?.length === 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {report.duplicate_domains?.length === 0 ? "PASSED" : "DUPLICATES"}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Domain Uniqueness</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Verifies 0 duplicate domain rows across the entire 850+ canonical store registry.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Duplicate Domains:</span>
                  <span className={`${report.duplicate_domains?.length === 0 ? "text-emerald-400" : "text-rose-400"} font-bold`}>
                    {report.duplicate_domains?.length || 0}
                  </span>
                </div>
              </motion.div>

              {/* Check 8: Zero-Price Listings */}
              <motion.div
                whileHover={animationStyle === "reduced" ? {} : { y: -4, scale: 1.015 }}
                transition={springTransition}
                className="apple-glass-card rounded-3xl p-5 sm:p-6 flex flex-col justify-between group border border-white/5"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                      Check 8
                    </span>
                    <span className={`text-xs font-semibold ${report.zero_price_issues?.length === 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {report.zero_price_issues?.length === 0 ? "PASSED" : "ZERO PRICE"}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-white mb-1.5">Zero Price Checks</h3>
                  <p className="text-xs text-zinc-400 mb-4 leading-relaxed">
                    Guarantees zero corrupt listings with $0.00 or undefined price payloads.
                  </p>
                </div>

                <div className="bg-black/30 rounded-2xl p-3 text-xs flex items-center justify-between font-mono border border-white/5">
                  <span className="text-zinc-400">Zero Price Items:</span>
                  <span className={`${report.zero_price_issues?.length === 0 ? "text-emerald-400" : "text-rose-400"} font-bold`}>
                    {report.zero_price_issues?.length || 0}
                  </span>
                </div>
              </motion.div>

            </div>
          </div>
        ) : null}
      </main>
    </IOSPageTransition>
  );
}

