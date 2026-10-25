"use client";

import { fmt2 } from "@/lib/format";
import React, { useState, useMemo } from "react";
import {
  Chart as ChartJS,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from "chart.js";
import { Line } from "react-chartjs-2";
import { PriceHistoryPoint, StockEventPoint } from "@/lib/api";
import { Layers } from "lucide-react";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { parseUTCDate } from "@/lib/dateUtils";

ChartJS.register(LinearScale, PointElement, LineElement, Title, Tooltip, Legend);

interface PriceChartProps {
  history: PriceHistoryPoint[];
  currencySymbol: string;
  /** When each store became unavailable / available again. A store's line is cut while it cannot be bought from. */
  stockEvents?: StockEventPoint[];
  /** Stores that say the item is unavailable right now: their prices are not drawn. */
  unavailableStores?: string[];
}

// One clearly different colour per store (the same colour on the line, its label and its button). The tracked store is no longer singled out: when every
// store is "primary" (as when each was added from its own page) they all had the same green and the lines could not be told apart.
const STORE_PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#9333ea", "#0891b2", "#db2777", "#4b5563"];
const OUT_OF_STOCK_COLOR = "#f43f5e";
const DAY_MS = 24 * 3600 * 1000;

type Pt = { x: number; y: number | null; native?: string; store?: string };

const OUT_LABELS: Record<string, string> = {
  third_party_only: "Not sold by this store",
  coming_soon: "Available soon",
  preorder: "Pre-order",
  backorder: "Back-order",
};
const outLabel = (status?: string | null) => (status && OUT_LABELS[status]) || "Not available";

const HOUR_MS = 3600 * 1000;
// Tick spacings (in hours) the time axis may use; the smallest one that keeps the axis to about 7 labels is chosen, so labels sit on whole hours or whole days.
const TICK_STEPS_H = [1, 2, 3, 6, 12, 24, 48, 72, 168, 336, 720];

const shortDate = (ms: number, withTime: boolean) => {
  const d = new Date(ms);
  const date = d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  // Whole hours only ("4 AM"): the minutes of a reading are in its hover card.
  return withTime ? `${date}, ${d.toLocaleTimeString("en-US", { hour: "numeric" })}` : date;
};

/** Round price ticks (1, 2, 2.5 or 5 times a power of ten) that cover min..max with about six labels. */
function niceTicks(min: number, max: number): number[] {
  const span = Math.max(max - min, 1e-9);
  const raw = span / 5;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((v) => v >= raw) ?? 10 * pow;
  const out: number[] = [];
  for (let t = Math.ceil(min / step) * step; t <= max + 1e-9; t += step) out.push(Math.round(t * 1e6) / 1e6);
  return out;
}

/** Whole-hour (or whole-day) tick positions between min and max, in the viewer's local time. */
function hourTicks(min: number, max: number): number[] {
  const spanH = Math.max(1, (max - min) / HOUR_MS);
  const stepH = TICK_STEPS_H.find((h) => spanH / h <= 7) ?? 720;
  const stepMs = stepH * HOUR_MS;
  const d = new Date(min);
  if (stepH >= 24) d.setHours(0, 0, 0, 0);
  else d.setMinutes(0, 0, 0);
  let t = d.getTime();
  while (t < min) t += stepMs;
  const out: number[] = [];
  for (; t <= max; t += stepMs) out.push(t);
  return out;
}

// Writes each store's name beside the last point of its line, in the line's colour, so the chart can be read without matching colours to the buttons.
const endLabels = {
  id: "endLabels",
  afterDatasetsDraw(chart: any) {
    const { ctx, chartArea } = chart;
    ctx.save();
    ctx.font = "600 11px -apple-system, sans-serif";
    ctx.textBaseline = "bottom";
    const taken: number[] = []; // label heights already used: a label that would sit on another one is moved up
    chart.data.datasets.forEach((ds: any, i: number) => {
      if (ds.rawStoreName === "__out_of_stock__") return;
      const meta = chart.getDatasetMeta(i);
      const pts = (ds.data as { x: number; y: number | null }[]).map((d, idx) => ({ d, idx })).filter((p) => p.d.y !== null);
      const last = pts[pts.length - 1];
      if (!last || !meta.data[last.idx]) return;
      const el = meta.data[last.idx];
      ctx.fillStyle = ds.backgroundColor;
      const text = String(ds.label);
      const w = ctx.measureText(text).width;
      const x = Math.min(el.x + 8, chartArea.right - w);
      let y = Math.max(chartArea.top + 12, el.y - 8);
      while (taken.some((t) => Math.abs(t - y) < 13)) y -= 13;
      taken.push(y);
      ctx.fillText(text, Math.max(chartArea.left, x - (el.x + 8 > chartArea.right - w ? 12 : 0)), Math.max(chartArea.top + 12, y));
    });
    ctx.restore();
  },
};

export const PriceChart: React.FC<PriceChartProps> = ({ history, currencySymbol, stockEvents, unavailableStores }) => {
  const { themeConfig, backgroundColor, playClickSound } = useSettings();
  const { currency, ratesAsOf, ratesAreLive } = useCurrency();
  const isLightMode = isColorLight(backgroundColor);
  const [hoveredStore, setHoveredStore] = useState<string | null>(null);
  // Which store lines are drawn: by default the best-price line plus the 3 cheapest stores; the chips switch any store on or off.
  const [storeOverride, setStoreOverride] = useState<Record<string, boolean>>({});
  const [showBest, setShowBest] = useState(true);
  const [timeRange, setTimeRange] = useState<"all" | "30d" | "7d" | "24h">("all");
  const [nowMs] = useState(() => Date.now()); // read once: reading the clock during render is impure

  // A store that says the item is unavailable now has no price to show: its line is not drawn (it is named under the chart instead).
  const safeHistory = useMemo(() => {
    const all = Array.isArray(history) ? history : [];
    const out = new Set(unavailableStores ?? []);
    const filtered = all.filter((h) => !out.has(h.store_name || "Retailer"));
    if (filtered.length < 3) return filtered;

    // Outlier protection: calculate median converted price and discard extreme anomalies (e.g. > 3.5x median or < 0.2x median)
    const validPrices = filtered
      .map((h) => (h.converted_price !== null && h.converted_price !== undefined ? h.converted_price : h.price))
      .filter((pr): pr is number => typeof pr === "number" && pr > 0)
      .sort((a, b) => a - b);
    if (validPrices.length < 3) return filtered;
    const median = validPrices[Math.floor(validPrices.length / 2)];
    return filtered.filter((h) => {
      const pr = h.converted_price !== null && h.converted_price !== undefined ? h.converted_price : h.price;
      if (typeof pr !== "number" || pr <= 0) return false;
      return pr <= median * 2.0 && pr >= median * 0.4;
    });
  }, [history, unavailableStores]);
  const everyStoreUnavailable = (history?.length ?? 0) > 0 && safeHistory.length === 0;

  // Every point is drawn in the display currency using the SERVER's converted figure (its live rates). A reading whose currency has no rate is left off,
  // never drawn at an invented one. When all readings share one currency that cannot be converted, the chart is drawn in that currency and says so.
  const nativeChartCurrency = useMemo(() => {
    if (safeHistory.length === 0) return null;
    if (safeHistory.some((h) => h.converted_price !== null && h.converted_price !== undefined)) return null;
    const codes = new Set(safeHistory.map((h) => (h.currency || "USD").toUpperCase()));
    return codes.size === 1 ? Array.from(codes)[0] : null;
  }, [safeHistory]);
  const chartCurrency = nativeChartCurrency ?? currency;
  const chartSymbol = nativeChartCurrency ? getCurrencySymbol(nativeChartCurrency) : currencySymbol;

  const rangeStart = useMemo(() => {
    if (timeRange === "all") return -Infinity;
    return nowMs - (timeRange === "24h" ? DAY_MS : timeRange === "7d" ? 7 * DAY_MS : 30 * DAY_MS);
  }, [timeRange, nowMs]);

  // Per store: its own readings, in time order. Nothing is filled in between or before them.
  const stores = useMemo(() => {
    const byStore = new Map<string, { points: { x: number; y: number; native?: string }[]; isPrimary: boolean }>();
    for (const h of safeHistory) {
      const y = nativeChartCurrency ? h.price : h.converted_price;
      if (y === null || y === undefined || !(y > 0)) continue;
      const x = parseUTCDate(h.recorded_at).getTime();
      if (!Number.isFinite(x)) continue;
      const name = h.store_name || "Retailer";
      const entry = byStore.get(name) ?? { points: [], isPrimary: false };
      entry.points.push({ x, y, native: h.price ? `${(h.currency || "").toUpperCase()} ${Number(h.price).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`.trim() : undefined });
      if (h.is_primary) entry.isPrimary = true;
      byStore.set(name, entry);
    }
    byStore.forEach((v) => {
      v.points.sort((a, b) => a.x - b.x);
      // Two readings of the same price a few minutes apart (a re-read right after a read) are one reading on the chart: drawn twice they look like a doubled dot.
      v.points = v.points.filter((p, i, all) => i === 0 || p.y !== all[i - 1].y || p.x - all[i - 1].x > 10 * 60 * 1000);
    });
    const names = Array.from(byStore.keys());
    if (names.length > 0 && !names.some((n) => byStore.get(n)!.isPrimary)) byStore.get(names[0])!.isPrimary = true;
    return byStore;
  }, [safeHistory, nativeChartCurrency]);

  // Unavailable periods per store: [from, until]; until is Infinity while it is still unavailable.
  const outWindows = useMemo(() => {
    const windows = new Map<string, { from: number; until: number; status?: string | null }[]>();
    const events = [...(stockEvents ?? [])].sort((a, b) => parseUTCDate(a.recorded_at).getTime() - parseUTCDate(b.recorded_at).getTime());
    for (const ev of events) {
      const t = parseUTCDate(ev.recorded_at).getTime();
      const list = windows.get(ev.store_name) ?? [];
      if (ev.in_stock === false) {
        if (!list.length || list[list.length - 1].until !== Infinity) list.push({ from: t, until: Infinity, status: ev.stock_status });
      } else if (list.length && list[list.length - 1].until === Infinity) {
        list[list.length - 1].until = t;
      }
      windows.set(ev.store_name, list);
    }
    return windows;
  }, [stockEvents]);

  const storeNames = Array.from(stores.keys());
  const spotlightStore = hoveredStore;
  // The 3 stores with the lowest latest price are drawn by default; any other store is one chip click away.
  const defaultShown = useMemo(() => {
    const ranked = storeNames
      .map((n) => ({ n, y: stores.get(n)!.points[stores.get(n)!.points.length - 1]?.y ?? Infinity }))
      .sort((a, b) => a.y - b.y)
      .slice(0, 3)
      .map((r) => r.n);
    return new Set(ranked);
  }, [storeNames, stores]);
  const isShown = (name: string) => storeOverride[name] ?? defaultShown.has(name);
  const shownNames = storeNames.filter(isShown);
  const shownKey = shownNames.join("");

  const built = useMemo(() => {
    const markerPoints: { x: number; y: number; store: string; status?: string | null }[] = [];
    const lines = shownNames.map((storeName) => {
      const group = stores.get(storeName)!;
      const windows = outWindows.get(storeName) ?? [];
      const data: Pt[] = [];
      let lastBefore: number | null = null;
      for (const p of group.points) {
        if (p.x < rangeStart) continue;
        const inside = windows.find((w) => p.x > w.from && p.x < w.until);
        if (inside) continue; // a price shown while the store says the item is unavailable is not drawn
        data.push({ x: p.x, y: p.y, native: p.native });
        lastBefore = p.y;
      }
      for (const w of windows) {
        if (w.from < rangeStart) continue;
        const before = group.points.filter((p) => p.x <= w.from).pop();
        markerPoints.push({ x: w.from, y: before ? before.y : lastBefore ?? NaN, store: storeName, status: w.status });
        if (!data.some((d) => d.y === null && d.x === w.from)) {
          // end the line at the moment the store became unavailable
          const idx = data.findIndex((d) => d.x > w.from);
          const gap: Pt = { x: w.from, y: null };
          if (idx === -1) data.push(gap);
          else data.splice(idx, 0, gap);
        }
      }
      const isSpotlighted = spotlightStore === storeName;
      const hasAnySpotlight = spotlightStore !== null;
      const color = STORE_PALETTE[storeNames.indexOf(storeName) % STORE_PALETTE.length];
      const faded = hasAnySpotlight && !isSpotlighted;
      return {
        label: storeName,
        rawStoreName: storeName,
        data,
        borderColor: faded ? "rgba(148, 163, 184, 0.2)" : color,
        backgroundColor: color,
        borderWidth: isSpotlighted ? 4.5 : 2.5,
        borderDash: [] as number[],
        pointBackgroundColor: faded ? "rgba(148, 163, 184, 0.2)" : color,
        pointBorderColor: "#ffffff",
        pointBorderWidth: 1.5,
        pointRadius: isSpotlighted ? 6 : data.length > 40 ? 2.5 : 4,
        pointHoverRadius: 9,
        tension: 0, // straight lines between real readings; no smoothing that could suggest prices between them
        stepped: "before" as const, // a price holds until the next reading changes it: horizontal first, then the step
        spanGaps: false,
        fill: false,
      };
    });
    const markers = {
      label: "Not available",
      rawStoreName: "__out_of_stock__",
      data: markerPoints.filter((m) => Number.isFinite(m.y)).map((m) => ({ x: m.x, y: m.y })),
      meta: markerPoints.filter((m) => Number.isFinite(m.y)),
      showLine: false,
      borderColor: OUT_OF_STOCK_COLOR,
      backgroundColor: "rgba(244, 63, 94, 0.15)",
      pointStyle: "crossRot" as const,
      pointRadius: 9,
      pointHoverRadius: 11,
      pointBorderWidth: 3,
      pointBorderColor: OUT_OF_STOCK_COLOR,
      fill: false,
    };
    // Best price: at every reading moment, the cheapest price among stores that can be bought from at that moment (a store inside an out-of-stock window is skipped).
    const bestData: Pt[] = [];
    if (showBest) {
      const times = Array.from(new Set(storeNames.flatMap((n) => stores.get(n)!.points.map((p) => p.x)))).filter((t) => t >= rangeStart).sort((a, b) => a - b);
      for (const t of times) {
        let best: { y: number; store: string; native?: string } | null = null;
        for (const n of storeNames) {
          if ((outWindows.get(n) ?? []).some((w) => t > w.from && t < w.until)) continue;
          const held = stores.get(n)!.points.filter((p) => p.x <= t).pop();
          if (held && (!best || held.y < best.y)) best = { y: held.y, store: n, native: held.native };
        }
        if (!best) continue;
        const prev = bestData[bestData.length - 1];
        if (prev && prev.y === best.y && prev.store === best.store) continue;
        bestData.push({ x: t, y: best.y, store: best.store, native: best.native });
      }
    }
    const bestLine = {
      label: "Best price",
      rawStoreName: "__best__",
      data: bestData,
      borderColor: spotlightStore ? "rgba(16, 185, 129, 0.35)" : "#10b981",
      backgroundColor: "#10b981",
      borderWidth: 3.5,
      borderDash: [] as number[],
      pointBackgroundColor: "#10b981",
      pointBorderColor: "#ffffff",
      pointBorderWidth: 1.5,
      pointRadius: 3,
      pointHoverRadius: 8,
      tension: 0,
      stepped: "before" as const,
      spanGaps: false,
      fill: false,
    };
    return { lines: bestData.length ? [bestLine, ...lines] : lines, markers };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shownKey, showBest, storeNames, stores, outWindows, rangeStart, spotlightStore, themeConfig]);

  const hasMarkers = built.markers.data.length > 0;
  const datasets = useMemo(() => (hasMarkers ? [...built.lines, built.markers] : built.lines), [hasMarkers, built]);

  // Y axis fitted to the plotted prices (never anchored at zero), X axis fitted to the readings.
  const bounds = useMemo(() => {
    const ys: number[] = [];
    const xs: number[] = [];
    for (const ds of datasets) for (const p of ds.data as Pt[]) {
      if (p.y !== null) ys.push(p.y);
      xs.push(p.x);
    }
    if (ys.length === 0) return null;
    const sortedYs = [...ys].sort((a, b) => a - b);
    const median = sortedYs[Math.floor(sortedYs.length / 2)];
    const validYs = sortedYs.length >= 3 ? sortedYs.filter((y) => y <= median * 2.0 && y >= median * 0.4) : sortedYs;
    const effectiveYs = validYs.length > 0 ? validYs : sortedYs;
    const lo = Math.min(...effectiveYs);
    const hi = Math.max(...effectiveYs);
    const pad = hi > lo ? (hi - lo) * 0.12 : hi * 0.05 || 1;
    const x0 = Math.min(...xs);
    const x1 = Math.max(...xs);
    const xpad = x1 > x0 ? Math.max((x1 - x0) * 0.05, 20 * 60 * 1000) : DAY_MS / 2;   // room for the dots at either end (a store read only once sits at the last time)
    // 24H / 7D / 30D show the whole window (the reading hours that are empty stay empty); All Time fits the readings.
    const windowed = Number.isFinite(rangeStart);
    return {
      yMin: Math.max(0, lo - pad),
      yMax: hi + pad,
      xMin: windowed ? rangeStart : x0 - xpad,
      xMax: windowed ? nowMs : x1 + xpad,
      spanMs: windowed ? nowMs - rangeStart : x1 - x0,
    };
  }, [datasets, rangeStart, nowMs]);

  const options = useMemo(() => {
    const grid = isLightMode ? "rgba(0, 0, 0, 0.05)" : "rgba(255, 255, 255, 0.04)";
    const tick = isLightMode ? "#475569" : "#64748b";
    return {
      responsive: true,
      maintainAspectRatio: false,
      parsing: false as const,
      animation: { duration: 250, easing: "easeOutQuart" as const },
      interaction: { mode: "nearest" as const, axis: "xy" as const, intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: isLightMode ? "rgba(255, 255, 255, 0.98)" : "rgba(10, 14, 23, 0.96)",
          titleColor: isLightMode ? "#09090b" : "#ffffff",
          bodyColor: isLightMode ? "#0284c7" : "#38bdf8",
          borderColor: isLightMode ? "rgba(0, 0, 0, 0.12)" : "rgba(255, 255, 255, 0.16)",
          borderWidth: 1,
          padding: 12,
          cornerRadius: 14,
          callbacks: {
            title: (items: any[]) => (items.length ? (items[0].dataset.rawStoreName === "__best__" ? "Best price (cheapest in-stock store)" : items[0].dataset.label || "Retailer") : ""),
            label: (ctx: any) => {
              if (ctx.dataset.rawStoreName === "__out_of_stock__") {
                const meta = ctx.dataset.meta?.[ctx.dataIndex];
                return ` ${outLabel(meta?.status)} from here (${meta?.store ?? "store"})`;
              }
              const store = ctx.dataset.rawStoreName === "__best__" && ctx.raw?.store ? ` at ${ctx.raw.store}` : "";
              return ` ${chartSymbol}${Number(ctx.parsed.y).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${store}`;
            },
            footer: (items: any[]) => (items.length ? `Read on ${new Date(items[0].parsed.x).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}` : ""),
          },
        },
      },
      scales: {
        x: {
          type: "linear" as const,
          min: bounds?.xMin,
          max: bounds?.xMax,
          grid: { color: grid },
          afterBuildTicks: (axis: any) => {
            axis.ticks = hourTicks(axis.min, axis.max).map((value) => ({ value }));
          },
          ticks: {
            color: tick,
            font: { size: 10, family: "-apple-system, sans-serif" },
            callback: (v: any) => shortDate(Number(v), (bounds?.spanMs ?? 0) < 4 * DAY_MS),
          },
        },
        y: {
          type: "linear" as const,
          min: bounds?.yMin,
          max: bounds?.yMax,
          beginAtZero: false,
          afterBuildTicks: (axis: any) => {
            const t = niceTicks(axis.min, axis.max);
            if (t.length >= 2) axis.ticks = t.map((value) => ({ value }));
          },
          grid: { color: grid },
          ticks: {
            color: tick,
            font: { size: 11, family: "-apple-system, sans-serif" },
            callback: (value: any) => `${chartSymbol}${Number(value).toLocaleString(undefined, { maximumFractionDigits: 0 })}`,
          },
        },
      },
    };
  }, [isLightMode, chartSymbol, chartCurrency, bounds]);

  const hasPlotted = datasets.some((ds) => (ds.data as Pt[]).some((p) => p.y !== null));
  if (everyStoreUnavailable || safeHistory.length === 0 || storeNames.length === 0 || (!hasPlotted && timeRange === "all")) {
    return (
      <div className="h-64 flex items-center justify-center border border-dashed border-white/10 rounded-2xl bg-white/[0.01] text-zinc-500 text-xs font-mono px-6 text-center">
        {everyStoreUnavailable
          ? "Every store that was read says the item is not available right now, so there is no price to draw."
          : safeHistory.length === 0
          ? "No price history recorded yet for this product."
          : storeNames.length === 0
          ? "The recorded prices are in currencies that cannot be converted to the display currency, so they are not drawn."
          : "Every store that was read says the item is not available right now, so there is no price to draw."}
      </div>
    );
  }

  const renderChip = (storeName: string) => {
    const group = stores.get(storeName)!;
    const shown = isShown(storeName);
    const isSpotlighted = spotlightStore === storeName;
    const latest = group.points[group.points.length - 1];
    const windows = outWindows.get(storeName) ?? [];
    const unavailableNow = windows.length > 0 && windows[windows.length - 1].until === Infinity;
    const dotColor = STORE_PALETTE[storeNames.indexOf(storeName) % STORE_PALETTE.length];
    return (
      <button
        key={storeName}
        type="button"
        aria-pressed={shown}
        onMouseEnter={() => setHoveredStore(storeName)}
        onMouseLeave={() => setHoveredStore(null)}
        onClick={() => {
          playClickSound();
          setStoreOverride((prev) => ({ ...prev, [storeName]: !shown }));
        }}
        className={`apple-button inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-all ${
          isSpotlighted ? "bg-white/15 text-white border border-white/30 shadow-lg" : shown ? "bg-white/[0.06] text-zinc-200 border border-white/20 hover:text-white" : "bg-transparent text-zinc-500 border border-white/10 hover:text-white"
        }`}
      >
        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: shown ? dotColor : "transparent", border: `2px solid ${dotColor}`, boxShadow: isSpotlighted ? `0 0 6px ${dotColor}` : "none" }} />
        <span className={`font-semibold ${shown ? "text-white" : ""}`}>{storeName}</span>
        {unavailableNow ? (
          <span className="font-mono text-[10px] text-rose-400">{outLabel(windows[windows.length - 1].status)}</span>
        ) : (
          <span className="font-mono text-[10px] opacity-80">
            {chartSymbol}
            {fmt2(latest.y)}
          </span>
        )}
      </button>
    );
  };

  return (
    <div className="w-full">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mb-4">
        <div className="flex flex-col gap-2 min-w-0 w-full sm:w-auto">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              aria-pressed={showBest}
              onClick={() => {
                playClickSound();
                setShowBest(!showBest);
              }}
              className={`apple-button inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold transition-all ${
                showBest ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" : "bg-white/[0.03] text-zinc-400 border border-white/10 hover:text-white"
              }`}
              title="The cheapest price among stores that could be bought from at each moment"
            >
              <Layers className="w-3 h-3" />
              <span>Best price</span>
            </button>
            {storeNames.filter((n) => isShown(n) || storeNames.length <= 6).map(renderChip)}
            {storeNames.length > 3 && (
              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  setStoreOverride({});
                }}
                className="px-2.5 py-1 rounded-full text-[11px] text-zinc-400 border border-white/10 hover:text-white"
              >
                Cheapest 3 only
              </button>
            )}
          </div>
          {storeNames.length > 6 && storeNames.some((n) => !isShown(n)) && (
            <details className="text-xs text-zinc-400">
              <summary className="cursor-pointer select-none hover:text-white">More stores ({storeNames.filter((n) => !isShown(n)).length}) - click to draw</summary>
              <div className="flex flex-wrap gap-1.5 mt-2 max-h-28 overflow-y-auto pr-1">{storeNames.filter((n) => !isShown(n)).map(renderChip)}</div>
            </details>
          )}
        </div>

        <div className="flex items-center gap-1 bg-black/40 p-1 rounded-full border border-white/10 self-start sm:self-auto">
          {[
            { id: "all", label: "All Time" },
            { id: "30d", label: "30D" },
            { id: "7d", label: "7D" },
            { id: "24h", label: "24H" },
          ].map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => {
                playClickSound();
                setTimeRange(r.id as any);
              }}
              className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold transition-all ${timeRange === r.id ? "bg-white text-black shadow-sm" : "text-zinc-400 hover:text-white"}`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <div className="h-64 sm:h-72 w-full relative">
        <Line data={{ datasets: datasets as any }} options={options as any}  />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-[11px] text-zinc-500">
        <span>
          Prices in {chartCurrency}
          {!nativeChartCurrency && ratesAreLive && ratesAsOf ? `, converted at the rates of ${new Date(ratesAsOf).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}` : ""}
          {!nativeChartCurrency && !ratesAreLive ? ", converted at approximate rates" : ""}.
        </span>
        <span>Each step is a price the store showed when it was read; it holds until the next reading changes it. Hover a point for the date and time it was read.</span>
        {hasMarkers && (
          <span className="inline-flex items-center gap-1 text-rose-400">
            <span aria-hidden>✕</span> the store stopped selling it here: its line is cut until it is available again
          </span>
        )}
      </div>
    </div>
  );
};
