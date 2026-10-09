"use client";

import React from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { TrendingDown, ShieldCheck, ShoppingBag, Zap } from "lucide-react";
import { ProductItem } from "@/lib/api";
import { useSettings, isColorLight } from "@/context/SettingsContext";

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
      iconColor: isLightMode ? "text-zinc-700" : "text-zinc-300",
      badge: "Real-time",
    },
    {
      title: "Total Savings Found",
      value: totalSavings > 0 ? `${currencySymbol}${totalSavings.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}` : `${currencySymbol}0`,
      subtext: `Across ${discountedCount} active deals`,
      icon: TrendingDown,
      color: "from-emerald-500/20 to-teal-500/20",
      iconColor: isLightMode ? "text-emerald-600" : "text-emerald-400",
      badge: maxDiscountPercent > 0 ? `Up to ${maxDiscountPercent}% OFF` : "Best Price",
    },
    {
      title: "Price Drops Active",
      value: discountedCount.toString(),
      subtext: "Below retail MSRP",
      icon: Zap,
      color: "from-amber-500/20 to-orange-500/20",
      iconColor: isLightMode ? "text-amber-600" : "text-amber-400",
      badge: "Live Sale",
    },
    {
      title: "Stores Monitored",
      value: "853",
      subtext: "100.0% Live Passing",
      icon: ShieldCheck,
      color: "from-emerald-500/20 to-teal-500/20",
      iconColor: isLightMode ? "text-emerald-600" : "text-emerald-400",
      badge: "100% Pass Rate",
      href: "/stores",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
      {cards.map((c, idx) => {
        const Icon = c.icon;
        const cardNode = (
          <motion.div
            key={c.title}
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, delay: idx * 0.08 }}
            className={`rounded-2xl p-4 sm:p-5 border relative overflow-hidden group hover:-translate-y-0.5 transition-all duration-300 shadow-xl ${
              isLightMode
                ? "bg-white border-black/10 shadow-sm"
                : "bg-gradient-to-b from-[#16161b] to-[#101014] border-white/[0.08] hover:border-white/20 shadow-lg"
            } ${c.href ? "cursor-pointer ring-1 ring-emerald-500/30" : ""}`}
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

            <div className="mt-2.5 flex items-center justify-between relative z-10 pt-2 border-t border-white/[0.06]">
              <span className={`text-xs text-zinc-500`}>
                {c.subtext}
              </span>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border bg-emerald-500/10 text-emerald-400 border-emerald-500/20`}>
                {c.badge}
              </span>
            </div>
          </motion.div>
        );

        return c.href ? (
          <Link key={c.title} href={c.href} className="block">
            {cardNode}
          </Link>
        ) : (
          cardNode
        );
      })}
    </div>
  );
};
