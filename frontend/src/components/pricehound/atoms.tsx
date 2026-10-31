"use client";

import React from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useCurrency } from "@/context/CurrencyContext";
import { getOptimizedImageUrl } from "@/lib/api";

export const EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

export const STORES: Record<string, { name: string; short: string; bg: string; fg: string }> = {
  amazon: { name: "Amazon", short: "a", bg: "#FF9900", fg: "#111111" },
  bestbuy: { name: "Best Buy", short: "BB", bg: "#FFE000", fg: "#0046BE" },
  walmart: { name: "Walmart", short: "W", bg: "#0071CE", fg: "#FFC220" },
  bh: { name: "B&H", short: "B&H", bg: "#111111", fg: "#E4002B" },
  target: { name: "Target", short: "◎", bg: "#CC0000", fg: "#FFFFFF" },
  newegg: { name: "Newegg", short: "N", bg: "#F7931E", fg: "#1B2A4A" },
  stockx: { name: "StockX", short: "X", bg: "#08A05C", fg: "#FFFFFF" },
  apple: { name: "Apple", short: "", bg: "#F5F5F7", fg: "#111111" },
  nike: { name: "Nike", short: "✓", bg: "#111111", fg: "#FFFFFF" },
};

export const StoreMark: React.FC<{ id: string; size?: number }> = ({ id, size = 22 }) => {
  const normalizedId = id.toLowerCase().replace(/[^a-z0-9]/g, "");
  const s = STORES[normalizedId] || {
    name: id,
    short: id.slice(0, 2).toUpperCase(),
    bg: "#27272a",
    fg: "#ffffff",
  };

  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-full font-bold leading-none ring-1 ring-white/10"
      style={{
        width: size,
        height: size,
        background: s.bg,
        color: s.fg,
        fontSize: Math.max(11, size * (s.short.length > 2 ? 0.3 : 0.42)),
      }}
      aria-label={s.name}
    >
      {normalizedId === "apple" ? (
        <svg viewBox="0 0 24 24" width={size * 0.5} height={size * 0.5} fill="currentColor">
          <path d="M16.4 12.6c0-2.4 2-3.5 2-3.6-1.1-1.6-2.8-1.8-3.4-1.8-1.4-.1-2.8.9-3.5.9-.7 0-1.8-.9-3-.8-1.5 0-3 .9-3.8 2.3-1.6 2.8-.4 7 1.2 9.3.8 1.1 1.7 2.4 2.9 2.3 1.2 0 1.6-.7 3-.7s1.8.7 3 .7c1.3 0 2.1-1.1 2.8-2.3.9-1.3 1.3-2.6 1.3-2.6s-2.5-1-2.5-3.7zM14.1 5.5c.6-.8 1.1-1.8 1-2.9-.9 0-2.1.6-2.7 1.4-.6.7-1.1 1.8-1 2.8 1 .1 2.1-.5 2.7-1.3z" />
        </svg>
      ) : (
        s.short
      )}
    </span>
  );
};

export const Price: React.FC<{
  amount: number;
  className?: string;
  testId?: string;
}> = ({ amount, className = "", testId }) => {
  const { formatPrice, currency } = useCurrency();

  return (
    <span className={`relative inline-flex overflow-hidden tabular-nums ${className}`} data-testid={testId}>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span
          key={`${currency}-${amount}`}
          initial={{ y: "100%", opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: "-100%", opacity: 0 }}
          transition={{ duration: 0.35, ease: EASE }}
          className="inline-block"
        >
          {formatPrice(amount)}
        </motion.span>
      </AnimatePresence>
    </span>
  );
};

export const SavingsBadge: React.FC<{
  pct: number;
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
  testId?: string;
}> = ({ pct, size = "md", className = "", testId }) => {
  const sizeClasses = {
    sm: "px-2 py-0.5 text-[11px]",
    md: "px-2.5 py-1 text-xs",
    lg: "px-3.5 py-1.5 text-sm",
    xl: "px-5 py-2.5 text-base font-extrabold tracking-tight shadow-xl",
  }[size];

  return (
    <span
      data-testid={testId}
      className={`inline-flex items-center gap-1 rounded-full bg-emerald-400 font-bold text-black ${sizeClasses} ${className}`}
    >
      -{Math.round(pct)}% OFF
    </span>
  );
};

export const ProductPod: React.FC<{
  src?: string;
  alt?: string;
  className?: string;
  imgClassName?: string;
  children?: React.ReactNode;
}> = ({ src, alt = "Product", className = "", imgClassName = "", children }) => {
  const optimized = src ? getOptimizedImageUrl(src, true) : "";
  return (
    <div
      className={`relative overflow-hidden rounded-2xl bg-white/[0.04] border border-white/10 ${className}`}
    >
      {children}
      {optimized ? (
        <img
          src={optimized}
          alt={alt}
          className={`h-full w-full object-contain filter drop-shadow ${imgClassName}`}
          loading="lazy"
          onError={(e) => {
            (e.target as HTMLElement).style.display = "none";
          }}
        />
      ) : (
        <div className="flex h-full w-full items-center justify-center text-slate-500">
          <span className="text-3xl">📦</span>
        </div>
      )}
    </div>
  );
};

export const Reveal: React.FC<{
  children: React.ReactNode;
  delay?: number;
  className?: string;
}> = ({ children, delay = 0, className = "" }) => {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-40px" }}
      transition={{ duration: 0.7, ease: EASE, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
};
