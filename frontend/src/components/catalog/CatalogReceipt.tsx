"use client";

import React from "react";
import Link from "next/link";
import { CatalogRow, sparkPoints } from "./useCatalogRows";

const STATUS: Record<CatalogRow["tone"], { label: (pct: number) => string; cls: string }> = {
  down: { label: (p) => `DROPPED ${Math.abs(p).toFixed(1)}%`, cls: "border-[#E4572E] text-[#B3391A]" },
  up: { label: (p) => `UP ${Math.abs(p).toFixed(1)}%`, cls: "border-[#8A8F98] text-[#4B5058]" },
  flat: { label: () => "STEADY", cls: "border-[#8A8F98] text-[#4B5058]" },
  none: { label: () => "NO HISTORY YET", cls: "border-[#8A8F98] text-[#4B5058]" },
};

const ZIG = "linear-gradient(-45deg, transparent 9px, #F7F5EE 0), linear-gradient(45deg, transparent 9px, #F7F5EE 0)";

/** Receipt: the watchlist as a shop receipt, one line per product with its price, a tiny history and a status tag. */
export function CatalogReceipt({ rows, symbolLabel }: { rows: CatalogRow[]; symbolLabel?: string }) {
  const cheaper = rows.filter((r) => r.tone === "down").length;
  return (
    <section aria-label="Tracked products as a receipt" className="catalog-paper mx-auto w-full max-w-[640px] drop-shadow-[0_12px_18px_rgba(0,0,0,0.25)] my-3">
      <div aria-hidden="true" style={{ height: 14, backgroundImage: ZIG, backgroundSize: "18px 18px", backgroundPosition: "0 100%", transform: "scaleY(-1)" }} />
      <div className="bg-[#F7F5EE] text-[#1B1B1B] px-6 sm:px-8 pt-2 pb-5 font-mono">
        <div className="text-center pt-2">
          <h3 className="text-2xl sm:text-3xl font-extrabold tracking-tight">YOUR WATCHLIST</h3>
          <div className="text-xs text-[#4B5058] mt-1">{rows.length} {rows.length === 1 ? "ITEM" : "ITEMS"}{symbolLabel ? ` · ${symbolLabel}` : ""}</div>
        </div>
        <div className="border-t-2 border-dashed border-[#1B1B1B]/35 my-3.5" />
        {rows.map((r) => (
          <Link key={r.id} href={`/products/${r.id}`} className="block py-2 hover:bg-black/[0.04] -mx-2 px-2 rounded-lg">
            <div className="flex items-baseline justify-between gap-4">
              <span className="font-bold text-sm sm:text-base leading-snug line-clamp-2">{r.title}</span>
              <span className={`font-bold whitespace-nowrap tabular-nums ${r.price > 0 ? "text-lg sm:text-xl" : "text-sm"}`}>{r.priceText}</span>
            </div>
            <div className="flex items-center justify-between gap-3 mt-1 text-xs">
              <span className="text-[#4B5058] truncate">{r.store}{r.isLow ? " · lowest in 90 days" : ""}</span>
              {r.history.length >= 2 && (
                <svg viewBox="0 0 90 26" width="90" height="26" role="img" aria-label="Recent price history">
                  <polyline points={sparkPoints(r.history, 90, 26)} fill="none" stroke="#1B1B1B" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
            </div>
            <div className="mt-1.5 flex justify-end">
              <span className={`inline-flex items-center rounded-full border-2 px-3 py-0.5 text-[11px] font-bold tracking-wider whitespace-nowrap ${STATUS[r.tone].cls}`}>
                {STATUS[r.tone].label(r.pct)}
              </span>
            </div>
            <div className="border-t-2 border-dashed border-[#1B1B1B]/35 mt-2" />
          </Link>
        ))}
        <div className="flex justify-between items-baseline font-bold pt-3 text-sm">
          <span>CHEAPER THAN AT FIRST</span>
          <span className="text-2xl font-extrabold text-[#E4572E] tabular-nums">{cheaper}</span>
        </div>
      </div>
      <div aria-hidden="true" style={{ height: 14, backgroundImage: ZIG, backgroundSize: "18px 18px", backgroundPosition: "0 100%" }} />
    </section>
  );
}
