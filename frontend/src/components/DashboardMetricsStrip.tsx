"use client";

import React from "react";
import { TrendingDown, ShoppingBag, Zap, Store } from "lucide-react";
import { ProductItem } from "@/lib/api";

interface DashboardMetricsStripProps {
  products: ProductItem[];
  currencySymbol: string;
}

/**
 * Four plain counts about the products on screen. Savings are the gap to each store's own list price, and are only added up for products
 * whose price and list price are both in the display currency (a list price in another currency is never mixed in).
 */
export const DashboardMetricsStrip: React.FC<DashboardMetricsStripProps> = ({ products, currencySymbol }) => {
  let gapTotal = 0;
  let belowList = 0;
  let storeListings = 0;

  for (const p of products) {
    storeListings += p.store_count || 0;
    const price = p.best_price;
    const list = p.original_price_converted;
    if (typeof price === "number" && typeof list === "number" && price > 0 && list > price) {
      gapTotal += list - price;
      belowList += 1;
    }
  }

  const cards = [
    { title: "Products tracked", value: String(products.length), note: products.length === 1 ? "product" : "products on this page", icon: ShoppingBag },
    {
      title: "Below list price",
      value: String(belowList),
      note: belowList === 1 ? "product is under its store's list price" : "products are under their store's list price",
      icon: Zap,
    },
    {
      title: "Gap to list prices",
      value: `${currencySymbol}${gapTotal.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`,
      note: "added up across those products",
      icon: TrendingDown,
    },
    { title: "Store listings", value: String(storeListings), note: "prices being followed", icon: Store },
  ];

  return (
    <section aria-label="Catalog summary" className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div key={c.title} className="rounded-2xl p-4 sm:p-5 border border-[var(--border)] bg-[var(--surface)] min-w-0">
            <div className="flex items-center justify-between gap-2 mb-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--foreground-muted)]">{c.title}</h3>
              <span className="p-2 rounded-xl border border-[var(--border)] bg-[var(--pill-bg)] text-[var(--accent-text)]" aria-hidden="true">
                <Icon className="w-4 h-4" />
              </span>
            </div>
            <div className="text-2xl sm:text-3xl font-black tracking-tight tabular-nums text-[var(--foreground)] break-words">{c.value}</div>
            <p className="mt-2 pt-2 border-t border-[var(--border)] text-xs text-[var(--foreground-muted)]">{c.note}</p>
          </div>
        );
      })}
    </section>
  );
};
