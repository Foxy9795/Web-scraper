"use client";

import React from "react";
import { motion } from "framer-motion";
import { TrendingDown, ShieldCheck, Sparkles, ShoppingBag, ArrowDownRight, Zap } from "lucide-react";
import { ProductItem } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

interface DashboardMetricsStripProps {
  products: ProductItem[];
  currencySymbol: string;
}

export const DashboardMetricsStrip: React.FC<DashboardMetricsStripProps> = ({
  products,
  currencySymbol,
}) => {
  const { themeConfig } = useSettings();

  // Aggregate statistics
  const totalTracked = products.length;
  
  // Calculate total savings across all deals
  let totalSavings = 0;
  let discountedCount = 0;
  let maxDiscountPercent = 0;

  products.forEach((p) => {
    const orig = p.original_price_converted || p.original_price;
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
      subtext: "Live multi-store sync",
      icon: ShoppingBag,
      color: "from-zinc-800/40 to-zinc-900/60",
      borderColor: "border-zinc-700/60",
      iconColor: "text-zinc-300",
      badge: "Real-time",
    },
    {
      title: "Total Savings Found",
      value: totalSavings > 0 ? `${currencySymbol}${totalSavings.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}` : `${currencySymbol}0`,
      subtext: `Across ${discountedCount} active deals`,
      icon: TrendingDown,
      color: "from-emerald-500/20 to-teal-500/20",
      borderColor: "border-emerald-500/30",
      iconColor: "text-emerald-400",
      badge: maxDiscountPercent > 0 ? `Up to ${maxDiscountPercent}% OFF` : "Best Price",
    },
    {
      title: "Price Drops Active",
      value: discountedCount.toString(),
      subtext: "Below original MSRP",
      icon: Zap,
      color: "from-amber-500/20 to-orange-500/20",
      borderColor: "border-amber-500/30",
      iconColor: "text-amber-400",
      badge: "Active Sale",
    },
    {
      title: "Network Coverage",
      value: "850+",
      subtext: "Stores monitored",
      icon: ShieldCheck,
      color: "from-purple-500/20 to-pink-500/20",
      borderColor: "border-purple-500/30",
      iconColor: "text-purple-400",
      badge: "Anti-Bot Protected",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8">
      {cards.map((c, idx) => {
        const Icon = c.icon;
        return (
          <motion.div
            key={c.title}
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, delay: idx * 0.08 }}
            className={`apple-glass-card rounded-2xl p-4 sm:p-5 border ${c.borderColor} relative overflow-hidden group hover:scale-[1.02] transition-all duration-300 shadow-lg`}
          >
            {/* Ambient background glow */}
            <div className={`absolute -right-8 -top-8 w-24 h-24 bg-gradient-to-br ${c.color} rounded-full blur-2xl group-hover:scale-150 transition-all duration-500 opacity-60`} />

            <div className="flex items-center justify-between mb-3 relative z-10">
              <span className="text-xs font-semibold text-zinc-400 dark:text-zinc-400 uppercase tracking-wider">
                {c.title}
              </span>
              <div className={`p-2 rounded-xl bg-zinc-900/40 dark:bg-zinc-900/60 border border-zinc-700/50 ${c.iconColor}`}>
                <Icon className="w-4 h-4" />
              </div>
            </div>

            <div className="flex items-baseline gap-2 relative z-10">
              <span className="text-2xl sm:text-3xl font-black tracking-tight text-white">
                {c.value}
              </span>
            </div>

            <div className="mt-2 flex items-center justify-between relative z-10">
              <span className="text-xs text-zinc-500 dark:text-zinc-400">
                {c.subtext}
              </span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-zinc-900/60 text-zinc-300 border border-zinc-700/40">
                {c.badge}
              </span>
            </div>
          </motion.div>
        );
      })}
    </div>
  );
};
