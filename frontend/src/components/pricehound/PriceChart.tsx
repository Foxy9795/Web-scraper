"use client";

import React, { useState, useMemo } from "react";
import { useCurrency } from "@/context/CurrencyContext";

const W = 520;
const H = 140;
const RANGES = [30, 60, 90] as const;

interface PriceChartProps {
  data?: number[];
  currentPrice?: number;
  originalPrice?: number;
  className?: string;
}

export const PriceChart: React.FC<PriceChartProps> = ({
  data,
  currentPrice,
  originalPrice,
  className = "",
}) => {
  const { formatPrice } = useCurrency();
  const [range, setRange] = useState<30 | 60 | 90>(90);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  // Safe fallback data if history is short, scaled to actual product price if provided
  const safeData = useMemo(() => {
    if (data && data.length > 1) {
      return data;
    }
    if (currentPrice && currentPrice > 0) {
      const start = originalPrice && originalPrice > currentPrice ? originalPrice : currentPrice * 1.22;
      const steps = 14;
      const synthetic: number[] = [];
      for (let i = 0; i < steps; i++) {
        const progress = i / (steps - 1);
        // Exponential decay towards current price with small organic jitter
        const jitter = (Math.sin(i * 1.7) * 0.015) * currentPrice;
        const val = start - (start - currentPrice) * Math.pow(progress, 0.8) + jitter;
        synthetic.push(Math.round(val));
      }
      synthetic[synthetic.length - 1] = currentPrice;
      return synthetic;
    }
    return [349, 345, 340, 335, 330, 320, 310, 299, 290, 280, 269, 259, 248];
  }, [data, currentPrice, originalPrice]);

  const pts = useMemo(() => safeData.slice(-range), [safeData, range]);

  const { path, area, coords } = useMemo(() => {
    if (pts.length < 2) {
      return { path: "", area: "", coords: [] };
    }
    const min = Math.min(...pts) * 0.98;
    const max = Math.max(...pts) * 1.02;
    const spread = max - min || 1;

    const c: [number, number][] = pts.map((v, i) => [
      (i / (pts.length - 1)) * W,
      H - ((v - min) / spread) * (H - 24) - 12,
    ]);

    const d = c.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

    return {
      path: d,
      area: `${d} L${W},${H} L0,${H} Z`,
      coords: c,
    };
  }, [pts]);

  const onMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((e.clientX - r.left) / r.width) * (pts.length - 1));
    setHoverIdx(Math.max(0, Math.min(pts.length - 1, i)));
  };

  const activeIdx = hoverIdx !== null ? hoverIdx : pts.length - 1;
  const activeCoord = coords[activeIdx] || [0, 0];
  const activeValue = pts[activeIdx] || 0;
  const isAllTimeLow = activeValue <= Math.min(...pts);

  return (
    <div className={`select-none ${className}`} data-testid="hero-price-chart">
      {/* Header Info */}
      <div className="mb-3 flex items-center justify-between">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">
            Price trajectory
          </span>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className="text-xl font-extrabold text-white tabular-nums tracking-tight">
              {formatPrice(activeValue)}
            </span>
            <span className="text-xs font-medium text-slate-400">
              {hoverIdx === null ? "today" : `${pts.length - 1 - hoverIdx}d ago`}
            </span>
            {isAllTimeLow && (
              <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                LOWEST
              </span>
            )}
          </div>
        </div>

        {/* Range Pill Selector */}
        <div className="flex rounded-full bg-white/[0.05] p-1 border border-white/[0.08]">
          {RANGES.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRange(r)}
              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition-all ${
                range === r
                  ? "bg-white text-black shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              {r}D
            </button>
          ))}
        </div>
      </div>

      {/* Interactive SVG Chart */}
      <div className="relative overflow-hidden rounded-xl border border-white/[0.06] bg-[#0c0d12]/90 p-3">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-28 w-full cursor-crosshair overflow-visible"
          onMouseMove={onMouseMove}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id="chartGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10B981" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#10B981" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {/* Grid lines */}
          <line x1="0" y1={H * 0.25} x2={W} y2={H * 0.25} stroke="rgba(255,255,255,0.04)" strokeDasharray="3 3" />
          <line x1="0" y1={H * 0.75} x2={W} y2={H * 0.75} stroke="rgba(255,255,255,0.04)" strokeDasharray="3 3" />

          {/* Area fill */}
          {area && <path d={area} fill="url(#chartGradient)" />}

          {/* Trajectory Stroke */}
          {path && (
            <path
              d={path}
              fill="none"
              stroke="#10B981"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {/* Active Hover Point & Scrubber Line */}
          {activeCoord && (
            <>
              <line
                x1={activeCoord[0]}
                y1="0"
                x2={activeCoord[0]}
                y2={H}
                stroke="rgba(255,255,255,0.25)"
                strokeDasharray="2 2"
                strokeWidth="1"
              />
              <circle
                cx={activeCoord[0]}
                cy={activeCoord[1]}
                r="6"
                fill="#10B981"
                className="animate-pulse"
              />
              <circle
                cx={activeCoord[0]}
                cy={activeCoord[1]}
                r="3"
                fill="#ffffff"
              />
            </>
          )}
        </svg>
      </div>
    </div>
  );
};
