"use client";

import React, { useState, useMemo } from "react";
import { getCurrencySymbol } from "@/context/CurrencyContext";

const W = 520;
const H = 140;

interface PriceChartProps {
  /** Readings, oldest first, all in `currency`. Nothing is made up: fewer than 2 readings draws no line. */
  data?: number[];
  /** The currency the readings are in (a symbol or code is shown with every figure). */
  currency?: string;
  className?: string;
}

/**
 * Small price trajectory for the quick view. It draws only the readings it is given (never an estimated or filled-in history), says how many
 * there are, and makes no "lowest" or "good price" claim (that needs 3+ readings over 7+ days, which a bare list of prices cannot show).
 */
export const PriceChart: React.FC<PriceChartProps> = ({ data, currency = "USD", className = "" }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const pts = useMemo(() => (data ?? []).filter((n) => Number.isFinite(n) && n > 0), [data]);
  const symbol = getCurrencySymbol(currency);
  const fmt = (v: number) => `${symbol}${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  const { path, area, coords } = useMemo(() => {
    if (pts.length < 2) return { path: "", area: "", coords: [] as [number, number][] };
    const min = Math.min(...pts);
    const max = Math.max(...pts);
    const spread = max - min || 1;
    const c: [number, number][] = pts.map((v, i) => [(i / (pts.length - 1)) * W, H - 14 - ((v - min) / spread) * (H - 28)]);
    const d = c.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    return { path: d, area: `${d} L${W},${H} L0,${H} Z`, coords: c };
  }, [pts]);

  if (pts.length < 2) {
    return (
      <div className={`rounded-xl border border-dashed border-[var(--border)] px-4 py-6 text-center text-sm text-[var(--foreground-muted)] ${className}`} data-testid="hero-price-chart">
        {pts.length === 1 ? `One reading so far (${fmt(pts[0])}). A chart needs at least two.` : "No price history yet."}
      </div>
    );
  }

  const activeIdx = hoverIdx !== null ? hoverIdx : pts.length - 1;
  const [ax, ay] = coords[activeIdx];
  const readingsBack = pts.length - 1 - activeIdx;

  return (
    <div className={`select-none ${className}`} data-testid="hero-price-chart">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--foreground-muted)]">Price history</span>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className="text-xl font-extrabold tabular-nums tracking-tight text-[var(--foreground)]">{fmt(pts[activeIdx])}</span>
            <span className="text-xs font-medium text-[var(--foreground-muted)]">{readingsBack === 0 ? "latest reading" : `${readingsBack} ${readingsBack === 1 ? "reading" : "readings"} earlier`}</span>
          </div>
        </div>
        <span className="text-xs text-[var(--foreground-muted)]">{pts.length} readings</span>
      </div>

      <div className="relative overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-28 w-full cursor-crosshair overflow-visible"
          role="img"
          aria-label={`Price history: ${pts.length} readings, from ${fmt(pts[0])} to ${fmt(pts[pts.length - 1])}`}
          onMouseMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            const i = Math.round(((e.clientX - r.left) / r.width) * (pts.length - 1));
            setHoverIdx(Math.max(0, Math.min(pts.length - 1, i)));
          }}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id="qvChartGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.3" />
              <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
            </linearGradient>
          </defs>
          <line x1="0" y1={H * 0.25} x2={W} y2={H * 0.25} stroke="var(--border)" strokeDasharray="3 3" />
          <line x1="0" y1={H * 0.75} x2={W} y2={H * 0.75} stroke="var(--border)" strokeDasharray="3 3" />
          <path d={area} fill="url(#qvChartGradient)" />
          <path d={path} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          <line x1={ax} y1="0" x2={ax} y2={H} stroke="var(--foreground-muted)" strokeDasharray="2 2" strokeWidth="1" />
          <circle cx={ax} cy={ay} r="5" fill="var(--accent)" stroke="var(--surface-elevated)" strokeWidth="2" />
        </svg>
      </div>
    </div>
  );
};
