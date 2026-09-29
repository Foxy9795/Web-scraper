"use client";

import React from "react";
import Link from "next/link";
import { Flame, TrendingDown, Store, Zap, Globe, Sparkles } from "lucide-react";

const TICKER_ITEMS = [
  {
    icon: Flame,
    color: "text-amber-400",
    badge: "PRICE DROP",
    text: "AMD Ryzen 7 7800X3D now $389.00 at Walmart & Newegg vs $449.99 Amazon",
    delta: "Save $60.99 (14% off)",
    href: "/products/2",
  },
  {
    icon: TrendingDown,
    color: "text-emerald-400",
    badge: "BEST DEAL",
    text: "Sony WH-1000XM5 down to $348.00 at Best Buy (Lowest online)",
    delta: "Save $51.99",
    href: "/products/1",
  },
  {
    icon: Store,
    color: "text-cyan-400",
    badge: "850 STORES",
    text: "Live price comparison across Walmart, Amazon, Target, Best Buy, Newegg & Nike",
    delta: "100% In-Stock Verified",
    href: "/stores",
  },
  {
    icon: Sparkles,
    color: "text-purple-400",
    badge: "SMART ARBITRAGE",
    text: "Nike Air Max 270 at $129.99 (beats retail by $30.01)",
    delta: "19% Savings",
    href: "/products/3",
  },
  {
    icon: Globe,
    color: "text-rose-400",
    badge: "GLOBAL CURRENCY",
    text: "Real-time automatic currency conversion across USD, EUR, GBP, INR, JPY, AUD",
    delta: "Zero Hidden Fees",
    href: "/settings",
  },
];

export const ArbitrageTicker: React.FC = () => {
  return (
    <div className="w-full bg-[#0d0d10] border-y border-white/[0.08] overflow-hidden select-none py-2 z-40 relative">
      <div className="flex w-max animate-marquee hover:[animation-play-state:paused] items-center">
        {/* Render twice for continuous infinite marquee loop */}
        {[...TICKER_ITEMS, ...TICKER_ITEMS].map((item, idx) => {
          const Icon = item.icon;
          return (
            <Link
              key={idx}
              href={item.href}
              className="inline-flex items-center gap-2.5 mx-6 text-xs text-zinc-300 hover:text-white transition-colors group cursor-pointer"
            >
              <span className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.1] text-[10px] font-bold tracking-wider text-zinc-300 group-hover:border-emerald-500/50 group-hover:text-emerald-400 transition-colors">
                <Icon className={`w-3 h-3 ${item.color}`} />
                {item.badge}
              </span>
              <span className="font-medium text-zinc-300 group-hover:text-white transition-colors">
                {item.text}
              </span>
              <span className="font-bold text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                {item.delta}
              </span>
            </Link>
          );
        })}
      </div>
    </div>
  );
};
