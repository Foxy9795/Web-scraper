"use client";

import React, { useMemo, useState } from "react";
import { useCurrency } from "@/context/CurrencyContext";

const W = 520;
const H = 150;
const L = 58;
const R = 12;
const T = 10;
const B = 24;
const DAY = 86_400_000;
const RANGES = [30, 60, 90] as const;

export type ChartReading = { t: number; v: number };

interface PriceChartProps {
  /** Real readings of one store, oldest first, already in the display currency (never converted again here). */
  points: ChartReading[];
  /** The store those readings come from. */
  storeName?: string;
  className?: string;
}

/**
 * Quick-view price line: the recorded readings of the cheapest store, placed by the date they were read, joined by straight lines, with the price range
 * and the first and last date labelled. Nothing is invented: fewer than two readings in the range say so instead of drawing a curve.
 */
export const PriceChart: React.FC<PriceChartProps> = ({ points, storeName, className = "" }) => {
  const { currencySymbol } = useCurrency();
  const [range, setRange] = useState<30 | 60 | 90>(90);
  const [hover, setHover] = useState<number | null>(null);

  const money = (n: number) => `${currencySymbol}${n.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: n >= 1000 ? 0 : 2 })}`;
  const day = (t: number) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" });

  const shown = useMemo(() => {
    const newest = points.length ? points[points.length - 1].t : 0;
    return points.filter((p) => p.t >= newest - range * DAY);
  }, [points, range]);

  const geo = useMemo(() => {
    if (shown.length < 2) return null;
    const x0 = shown[0].t;
    const x1 = shown[shown.length - 1].t;
    const lo = Math.min(...shown.map((p) => p.v));
    const hi = Math.max(...shown.map((p) => p.v));
    const sx = (t: number) => L + (x1 > x0 ? ((t - x0) / (x1 - x0)) * (W - L - R) : 0);
    const sy = (v: number) => T + (hi > lo ? (1 - (v - lo) / (hi - lo)) * (H - T - B) : (H - T - B) / 2);
    const c = shown.map((p) => [sx(p.t), sy(p.v)] as [number, number]);
    const path = c.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    return { x0, x1, lo, hi, c, path, sy };
  }, [shown]);

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!geo) return;
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    geo.c.forEach(([x], i) => {
      if (Math.abs(x - px) < Math.abs(geo.c[best][0] - px)) best = i;
    });
    setHover(best);
  };

  const active = geo ? (hover !== null ? hover : shown.length - 1) : null;
  const reading = active !== null ? shown[active] : null;

  return (
    <div className={`select-none ${className}`} data-testid="hero-price-chart">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">Price readings{storeName ? ` · ${storeName}` : ""}</span>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className="text-xl font-extrabold text-white tabular-nums tracking-tight">{reading ? money(reading.v) : "—"}</span>
            <span className="text-xs font-medium text-slate-400">{reading ? (hover === null ? `last read ${day(reading.t)}` : `read ${day(reading.t)}`) : "not enough readings yet"}</span>
          </div>
        </div>
        <div className="flex rounded-full border border-white/[0.08] bg-white/[0.05] p-1">
          {RANGES.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRange(r)}
              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition-all ${range === r ? "bg-white text-black shadow-sm" : "text-slate-400 hover:text-white"}`}
            >
              {r}D
            </button>
          ))}
        </div>
      </div>

      <div className="relative overflow-hidden rounded-xl border border-white/[0.06] bg-[#0c0d12]/90 p-3">
        {geo ? (
          <svg viewBox={`0 0 ${W} ${H}`} className="h-32 w-full cursor-crosshair" onMouseMove={onMove} onMouseLeave={() => setHover(null)} role="img" aria-label={`Price readings from ${money(shown[0].v)} to ${money(shown[shown.length - 1].v)}`}>
            {[geo.hi, (geo.hi + geo.lo) / 2, geo.lo].map((v, i) => (
              <g key={i}>
                <line x1={L} x2={W - R} y1={geo.sy(v)} y2={geo.sy(v)} stroke="rgba(255,255,255,0.07)" strokeDasharray="3 3" />
                <text x={L - 6} y={geo.sy(v) + 3} textAnchor="end" fontSize="10" fill="#94a3b8">{geo.hi > geo.lo || i === 1 ? money(v) : ""}</text>
              </g>
            ))}
            <path d={geo.path} fill="none" stroke="#10B981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            {geo.c.map(([x, y], i) => (
              <circle key={i} cx={x} cy={y} r={i === active ? 5 : 2.5} fill={i === active ? "#ffffff" : "#10B981"} stroke="#10B981" strokeWidth={i === active ? 2 : 0} style={{ transition: "r 160ms ease" }} />
            ))}
            {active !== null && <line x1={geo.c[active][0]} x2={geo.c[active][0]} y1={T} y2={H - B} stroke="rgba(255,255,255,0.25)" strokeDasharray="2 2" />}
            <text x={L} y={H - 6} fontSize="10" textAnchor="start" fill="#94a3b8">{day(geo.x0)}</text>
            <text x={W - R} y={H - 6} fontSize="10" textAnchor="end" fill="#94a3b8">{day(geo.x1)}</text>
          </svg>
        ) : (
          <p className="flex h-32 items-center justify-center px-4 text-center text-xs text-slate-400">Only one reading in this range. The line appears after the next price change.</p>
        )}
      </div>
    </div>
  );
};
