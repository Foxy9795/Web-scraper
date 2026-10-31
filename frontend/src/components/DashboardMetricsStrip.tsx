"use client";

import React from "react";
import { motion } from "framer-motion";
import { TrendingDown, ShieldCheck, ShoppingBag, Zap } from "lucide-react";
import { ProductItem } from "@/lib/api";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useStoreCount } from "@/hooks/useStoreCount";

interface DashboardMetricsStripProps {
  products: ProductItem[];
  currencySymbol: string;
}

export const DashboardMetricsStrip: React.FC<DashboardMetricsStripProps> = ({
  products,
  currencySymbol,
}) => {
  const { themeConfig, backgroundColor } = useSettings();
  const isLightMode = isColorLight(backgroundColor);
  const storeCount = useStoreCount();

  // Aggregate statistics
  const totalTracked = products.length;
  
  // Calculate total savings across all deals
  let totalSavings = 0;
  let discountedCount = 0;
  let maxDiscountPercent = 0;

  products.forEach((p) => {
    if (p.in_stock === false) return;      // an unavailable item is not a deal
    // Converted values only: native prices may be in another currency and must never be added to the display-currency total.
    const orig = p.original_price_converted;
    const curr = p.best_price;
    if (orig && curr && orig > curr) {
      const diff = orig - curr;
      totalSavings += diff;
      discountedCount += 1;
      const pct = Math.round((diff / orig) * 100);
      if (pct > maxDiscountPercent) {
        maxDiscountPercent = pct;
      }
    }
  });

  const cards = [
    {
      title: "Tracked Products",
      value: totalTracked.toString(),
      subtext: "Products you follow",
      icon: ShoppingBag,
      iconColor: isLightMode ? "text-zinc-700" : "text-zinc-300",
      badge: "Tracked",
    },
    {
      title: "Savings vs list prices",
      value: totalSavings > 0 ? `${currencySymbol}${totalSavings.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}` : `${currencySymbol}0`,
      subtext: `Added up across ${discountedCount} products priced below their store's list price`,
      icon: TrendingDown,
      iconColor: isLightMode ? "text-emerald-600" : "text-emerald-400",
      badge: maxDiscountPercent > 0 ? `Up to ${maxDiscountPercent}% below list` : "At list price",
    },
    {
      title: "Below list price",
      value: discountedCount.toString(),
      subtext: "Priced under the store's own list price",
      icon: Zap,
      iconColor: isLightMode ? "text-amber-600" : "text-amber-400",
      badge: "Below list",
    },
    {
      title: "Stores on the list",
      value: storeCount !== null ? storeCount.toLocaleString() : "—",
      subtext: "US, UK, EU, India, Japan and more",
      icon: ShieldCheck,
      iconColor: isLightMode ? "text-purple-600" : "text-purple-400",
      badge: "List",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
      {cards.map((c, idx) => {
        const Icon = c.icon;
        return (
          <motion.div
            key={c.title}
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
            className={`rounded-2xl p-4 sm:p-5 border relative overflow-hidden group hover:-translate-y-0.5 transition-all duration-300 shadow-xl ${
              isLightMode
                ? "bg-white border-black/10 shadow-sm"
                : "bg-gradient-to-b from-[#16161b] to-[#101014] border-white/[0.08] hover:border-white/20 shadow-lg"
            }`}
          >
            <div className="flex items-center justify-between mb-2 relative z-10">
              <span className={`text-xs font-medium uppercase tracking-wider text-zinc-400`}>
                {c.title}
              </span>
              <div className={`p-2 rounded-xl border ${
                isLightMode ? "bg-black/[0.04] border-black/10" : "bg-white/[0.05] border-white/10"
              } ${c.iconColor}`}>
                <Icon className="w-4 h-4" />
              </div>
            </div>

            <div className="flex items-baseline gap-2 relative z-10 mb-1">
              <span className={`text-2xl sm:text-3xl font-black tracking-tight text-white`}>
                {c.value}
              </span>
            </div>

            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 relative z-10 pt-2 border-t border-white/[0.06]">
              <span className={`text-xs text-zinc-500 min-w-0 flex-1 basis-32`}>
                {c.subtext}
              </span>
              <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full border whitespace-nowrap shrink-0 bg-emerald-500/10 text-emerald-400 border-emerald-500/20`}>
                {c.badge}
              </span>
            </div>
          </motion.div>
        );
      })}
    </div>
  );
};
