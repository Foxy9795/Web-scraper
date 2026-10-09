"use client";

import React from "react";
import { motion } from "framer-motion";
import { Globe, Plane, ShieldCheck, ArrowUpRight, Sparkles, Percent, DollarSign } from "lucide-react";
import { GeoArbitrageData, GeoMarket } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

interface GeoArbitrageRadarProps {
  data: GeoArbitrageData;
  currencySymbol: string;
}

export const GeoArbitrageRadar: React.FC<GeoArbitrageRadarProps> = ({
  data,
  currencySymbol,
}) => {
  const { themeConfig } = useSettings();

  return (
    <div className="space-y-5">
      {/* Top Banner */}
      <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-zinc-900/80 via-black/90 to-transparent border border-blue-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="p-3 rounded-2xl bg-zinc-800/80 text-zinc-200 border border-zinc-700">
            <Globe className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-zinc-200">Global Geo-Arbitrage Radar</span>
              {data.has_arbitrage ? (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 flex items-center gap-1">
                  <Sparkles className="w-2.5 h-2.5" /> International Arbitrage Detected
                </span>
              ) : (
                <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-500/20 text-zinc-300 border border-slate-500/30">
                  Domestic Market Optimal
                </span>
              )}
            </div>
            <p className="text-xs text-zinc-300 mt-1 leading-relaxed">
              {data.actionable_insight}
            </p>
            {data.disclaimer && (
              <p className="text-[10px] text-amber-300/80 mt-1 leading-relaxed">{data.disclaimer}</p>
            )}
          </div>
        </div>

        {data.max_global_savings > 0 && (
          <div className="flex flex-col items-end shrink-0 pl-2">
            <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-400">Max Global Savings</span>
            <span className="text-lg sm:text-xl font-black text-emerald-400 font-mono">
              +{currencySymbol}{data.max_global_savings.toFixed(2)} ({data.max_global_savings_pct}%)
            </span>
          </div>
        )}
      </div>

      {/* Global Markets Table */}
      <div className="overflow-x-auto rounded-2xl border border-white/10 bg-black/20">
        <table className="w-full text-left text-xs text-zinc-300">
          <thead className="bg-white/[0.03] text-[10px] uppercase font-bold text-zinc-400 tracking-wider border-b border-white/10">
            <tr>
              <th className="py-3 px-4">Market</th>
              <th className="py-3 px-3">Local Price</th>
              <th className="py-3 px-3">Base Price</th>
              <th className="py-3 px-3">Shipping</th>
              <th className="py-3 px-3">Duty / Tariff</th>
              <th className="py-3 px-3">VAT Refund</th>
              <th className="py-3 px-4 text-right">Landed Net Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {data.markets.map((m) => {
              const isBest = m.is_best_global_deal;
              return (
                <tr
                  key={m.country_code}
                  className={`hover:bg-white/[0.02] transition-colors ${
                    isBest ? "bg-emerald-950/20 font-semibold text-white" : ""
                  }`}
                >
                  {/* Country / Market */}
                  <td className="py-3.5 px-4 flex items-center gap-2">
                    <span className="text-lg">{m.flag}</span>
                    <div>
                      <div className="font-bold flex items-center gap-1.5">
                        <span>{m.country_name}</span>
                        {isBest && (
                          <span className="text-[9px] font-bold px-1.5 py-0.2 rounded bg-emerald-500 text-black uppercase">
                            Lowest Landed
                          </span>
                        )}
                      </div>
                      <span className="text-[10px] text-zinc-500 font-mono">{m.retailer}</span>
                    </div>
                  </td>

                  {/* Native Currency Price */}
                  <td className="py-3.5 px-3 font-mono">
                    {m.currency_symbol}{m.native_price.toLocaleString()} <span className="text-[10px] text-zinc-500">{m.currency}</span>
                  </td>

                  {/* Base In User Currency */}
                  <td className="py-3.5 px-3 font-mono">
                    {currencySymbol}{m.base_in_user_currency.toFixed(2)}
                  </td>

                  {/* Shipping */}
                  <td className="py-3.5 px-3 font-mono text-zinc-400">
                    {m.shipping_cost > 0 ? `+${currencySymbol}${m.shipping_cost.toFixed(2)}` : "Free / Local"}
                  </td>

                  {/* Customs Duty */}
                  <td className="py-3.5 px-3 font-mono text-zinc-400">
                    <div>
                      {m.customs_duty > 0 ? `+${currencySymbol}${m.customs_duty.toFixed(2)}` : "$0.00"}
                    </div>
                    <span className="text-[9px] text-zinc-500 block">{m.duty_note}</span>
                  </td>

                  {/* VAT Refund */}
                  <td className="py-3.5 px-3 font-mono text-emerald-400">
                    <div>
                      {m.vat_refund > 0 ? `-${currencySymbol}${m.vat_refund.toFixed(2)}` : "—"}
                    </div>
                    {m.vat_refund > 0 && <span className="text-[9px] text-emerald-500/80 block">{m.vat_note}</span>}
                  </td>

                  {/* Total Landed Cost */}
                  <td className="py-3.5 px-4 text-right">
                    <div className={`font-mono text-sm font-black ${isBest ? "text-emerald-400" : "text-white"}`}>
                      {currencySymbol}{m.total_landed_cost.toFixed(2)}
                    </div>
                    {m.net_savings_amount > 0 && (
                      <span className="text-[10px] font-bold text-emerald-400 block font-mono">
                        Save {currencySymbol}{m.net_savings_amount.toFixed(2)} ({m.net_savings_pct}%)
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
