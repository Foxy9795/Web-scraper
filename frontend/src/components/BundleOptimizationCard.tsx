"use client";

import React from "react";
import { motion } from "framer-motion";
import { ShoppingCart, Store, Sparkles, TrendingDown, Target, CheckCircle2, AlertTriangle, ArrowRight, ExternalLink } from "lucide-react";
import { ProductGroupDetail } from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

interface BundleOptimizationCardProps {
  bundle: ProductGroupDetail;
}

export const BundleOptimizationCard: React.FC<BundleOptimizationCardProps> = ({ bundle }) => {
  const { currencySymbol } = useCurrency();
  const { themeConfig } = useSettings();

  const bestSplit = bundle.best_split_total;
  const totalMsrp = bundle.total_msrp;
  const totalSavings = bundle.total_savings;
  const savingsPct = bundle.total_savings_percent;
  const baskets = bundle.single_store_baskets || [];
  const budget = bundle.budget_analysis;

  return (
    <div className="space-y-6">
      {/* 1. Basket Summary Metrics Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Best Split Total */}
        <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl relative overflow-hidden">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Best Split Total</span>
            <span className="p-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <ShoppingCart className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="text-2xl font-black text-white font-mono tracking-tight">
            {currencySymbol}{bestSplit.toFixed(2)}
          </div>
          <div className="text-[11px] text-zinc-400 mt-1 flex items-center gap-1">
            <span>Cheapest store per item</span>
          </div>
        </div>

        {/* Combined MSRP & Savings */}
        <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl relative overflow-hidden">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Total Savings</span>
            <span className="p-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <TrendingDown className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="text-2xl font-black text-emerald-400 font-mono tracking-tight">
            {currencySymbol}{totalSavings.toFixed(2)}
          </div>
          <div className="text-[11px] text-zinc-400 mt-1">
            <span className="font-semibold text-emerald-400">{savingsPct}% off</span> total MSRP ({currencySymbol}{totalMsrp.toFixed(2)})
          </div>
        </div>

        {/* Target Budget Health */}
        <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl relative overflow-hidden col-span-1 sm:col-span-2">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Budget Tracker</span>
            <span className="p-1.5 rounded-xl bg-zinc-900 text-zinc-300 border border-zinc-700/60">
              <Target className="w-3.5 h-3.5" />
            </span>
          </div>

          {budget ? (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs font-semibold text-white">
                  Target: {currencySymbol}{budget.target_budget.toFixed(2)}
                </span>
                <span
                  className={`text-xs font-bold px-2 py-0.5 rounded-full border ${
                    budget.status === "UNDER_BUDGET"
                      ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                      : "bg-rose-500/10 text-rose-400 border-rose-500/30"
                  }`}
                >
                  {budget.status_label}
                </span>
              </div>

              {/* Progress Bar */}
              <div className="w-full h-2 rounded-full bg-zinc-900 border border-zinc-800 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    budget.status === "UNDER_BUDGET" ? "bg-emerald-500" : "bg-rose-500"
                  }`}
                  style={{ width: `${Math.min(100, budget.utilization_percent)}%` }}
                />
              </div>

              <div className="flex items-center justify-between text-[10px] text-zinc-400 mt-1">
                <span>{budget.utilization_percent}% budget utilized</span>
                <span>
                  {budget.remaining_budget >= 0
                    ? `Remaining: ${currencySymbol}${budget.remaining_budget.toFixed(2)}`
                    : `Overspend: ${currencySymbol}${Math.abs(budget.remaining_budget).toFixed(2)}`}
                </span>
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-between h-10">
              <span className="text-xs text-zinc-400">No target budget set for this bundle</span>
              <span className="text-[10px] font-medium px-2 py-1 rounded-full bg-zinc-900 text-zinc-400 border border-zinc-800">
                Optional
              </span>
            </div>
          )}
        </div>
      </div>

      {/* 2. Multi-Store Basket Comparison Table */}
      {baskets.length > 0 && (
        <div className="p-5 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h4 className="text-sm font-bold text-white tracking-tight flex items-center gap-2">
                <Store className="w-4 h-4 text-zinc-400" />
                <span>Single-Store Cart Optimizer</span>
              </h4>
              <p className="text-xs text-zinc-400">
                Compare buying all items from one merchant vs multi-store optimal split
              </p>
            </div>
            <div className="text-[11px] font-mono font-medium px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              Optimal: {currencySymbol}{bestSplit.toFixed(2)}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-800 text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                  <th className="pb-3">Retailer</th>
                  <th className="pb-3">Item Coverage</th>
                  <th className="pb-3">Total Basket Cost</th>
                  <th className="pb-3">Split Delta</th>
                  <th className="pb-3 text-right">Convenience Tradeoff</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-900">
                {/* Row 0: Optimal Multi-Store Split */}
                <tr className="bg-emerald-500/5">
                  <td className="py-3 font-semibold text-emerald-400 flex items-center gap-2">
                    <Sparkles className="w-4 h-4" />
                    <span>Optimal Multi-Store Split</span>
                  </td>
                  <td className="py-3">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                      <CheckCircle2 className="w-3 h-3" />
                      100% (All {bundle.item_count} items)
                    </span>
                  </td>
                  <td className="py-3 font-mono font-bold text-white">
                    {currencySymbol}{bestSplit.toFixed(2)}
                  </td>
                  <td className="py-3 font-mono text-emerald-400 font-bold">$0.00 (Baseline)</td>
                  <td className="py-3 text-right font-medium text-emerald-400">
                    Maximum Savings
                  </td>
                </tr>

                {/* Individual Store Rows */}
                {baskets.map((b) => (
                  <tr key={b.store_domain} className="hover:bg-zinc-900/40 transition-colors">
                    <td className="py-3 font-semibold text-white">
                      {b.store_name}
                      <span className="text-[10px] font-mono text-zinc-400 block font-normal">{b.store_domain}</span>
                    </td>
                    <td className="py-3">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          b.has_full_coverage
                            ? "bg-zinc-800 text-zinc-200 border border-zinc-700"
                            : "bg-amber-500/10 text-amber-300 border border-amber-500/30"
                        }`}
                      >
                        {b.items_available}/{b.total_items} items ({b.coverage_percent}%)
                      </span>
                    </td>
                    <td className="py-3 font-mono font-bold text-zinc-100">
                      {currencySymbol}{b.total_cost.toFixed(2)}
                    </td>
                    <td className="py-3 font-mono">
                      {b.price_difference_vs_split === 0 ? (
                        <span className="text-emerald-400 font-semibold">Matched Best</span>
                      ) : (
                        <span className="text-zinc-400">
                          +{currencySymbol}{b.price_difference_vs_split.toFixed(2)} (+{b.price_difference_pct}%)
                        </span>
                      )}
                    </td>
                    <td className="py-3 text-right">
                      {b.has_full_coverage ? (
                        b.price_difference_vs_split === 0 ? (
                          <span className="text-[11px] font-semibold text-emerald-400">Single Shipment</span>
                        ) : (
                          <span className="text-[11px] text-zinc-400">
                            Single checkout (+{currencySymbol}{b.price_difference_vs_split.toFixed(2)})
                          </span>
                        )
                      ) : (
                        <span className="text-[11px] text-amber-400/80">Missing {b.total_items - b.items_available} items</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
