"use client";

import { fmt2 } from "@/lib/format";
import React, { useState, useMemo, useEffect } from "react";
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
// 16 distinct hues (no two stores share one until there are more than sixteen); neighbours in the list differ strongly so two close lines are never alike
/** A store keeps ONE colour on every visit: it comes from the store's place in the alphabetical list, never from the order the chart happens to draw them in. */
const colorOfStore = (storeName: string, all: string[]) => STORE_PALETTE[[...all].sort().indexOf(storeName) % STORE_PALETTE.length];
const STORE_PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#9333ea", "#0891b2", "#db2777", "#65a30d", "#0d9488", "#7c3aed", "#ea580c", "#4f46e5", "#be123c", "#0369a1", "#a16207", "#475569"];
const OUT_OF_STOCK_COLOR = "#f43f5e";
const DAY_MS = 24 * 3600 * 1000;

type Pt = { x: number; y: number | null; native?: string; store?: string; key?: boolean };

const OUT_LABELS: Record<string, string> = {
  third_party_only: "Not sold by this store",
  coming_soon: "Available soon",
  preorder: "Pre-order",
  backorder: "Back-order",
};
const outLabel = (status?: string | null) => (status && OUT_LABELS[status]) || "Out of stock";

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
    ctx.textBaseline = "middle";
    const labels: { text: string; color: string; x: number; y: number; w: number; py: number; px: number }[] = [];
    chart.data.datasets.forEach((ds: any, i: number) => {
      if (ds.rawStoreName === "__out_of_stock__" || ds.rawStoreName === "__best__") return; // the best-price line is named by its button, not on the chart
      const meta = chart.getDatasetMeta(i);
      const pts = (ds.data as { x: number; y: number | null }[]).map((d, idx) => ({ d, idx })).filter((p) => p.d.y !== null);
      const last = pts[pts.length - 1];
      if (!last || !meta.data[last.idx]) return;
      const el = meta.data[last.idx];
      const text = String(ds.label);
      const w = ctx.measureText(text).width;
      labels.push({ text, color: ds.backgroundColor, x: Math.max(chartArea.left, Math.min(el.x + 8, chartArea.right - w)), y: el.y - 13, w, py: el.y, px: el.x });
    });
    // At most 4 names are written on the chart (the cheapest ending prices); every store is still named by its button above. Names are stacked at least
    // 14 px apart: pushed down from the top, then back up from the bottom, so none runs off the chart or lands on another. A short leader joins a name
    // that had to move to the end of its own line.
    labels.sort((a, b) => b.py - a.py);
    const shown = labels.slice(0, 4).sort((a, b) => a.y - b.y);
    let prev = -Infinity;
    for (const l of shown) {
      l.y = Math.max(chartArea.top + 8, Math.max(l.y, prev + 14));
      prev = l.y;
    }
    let next = chartArea.bottom - 6;
    for (let i = shown.length - 1; i >= 0; i--) {
      shown[i].y = Math.min(shown[i].y, next);
      next = shown[i].y - 14;
    }
    for (const l of shown) {
      if (Math.abs(l.y - l.py) > 4) {
        ctx.strokeStyle = l.color;
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(l.px + 2, l.py);
        ctx.lineTo(l.x - 2, l.y);
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      // a halo in the page colour keeps the name readable where its own line or a neighbour's passes behind it
      ctx.lineJoin = "round";
      ctx.lineWidth = 4;
      ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--surface").trim() || "#ffffff";
      ctx.strokeText(l.text, l.x, l.y);
      ctx.fillStyle = l.color;
      ctx.fillText(l.text, l.x, l.y);
    }
    ctx.restore();
  },
};

// A thin vertical line that glides after the cursor (eased frame by frame, never jumping), with a ring on the reading the tooltip is showing, so the date can be read off the axis.
const crosshair = {
  id: "crosshair",
  afterEvent(chart: any, args: any) {
    const e = args.event;
    if (!chart.chartArea) return;
    if (e.type === "mouseout") chart.$cxTarget = null;
    else if (e.type === "mousemove" && e.x !== null) chart.$cxTarget = Math.min(Math.max(e.x, chart.chartArea.left), chart.chartArea.right);
    else return;
    if (chart.$cxRaf || chart.$cxTarget === null || chart.$cxTarget === undefined) return;
    const step = () => {
      chart.$cxRaf = 0;
      const t = chart.$cxTarget;
      if (t === null || t === undefined) return;
      const cur = chart.$cx ?? t;
      const next = Math.abs(t - cur) < 0.4 ? t : cur + (t - cur) * 0.22;
      chart.$cx = next;
      chart.draw();
      if (next !== t) chart.$cxRaf = requestAnimationFrame(step);
    };
    chart.$cxRaf = requestAnimationFrame(step);
  },
  afterDatasetsDraw(chart: any) {
    const target = chart.$cxTarget;
    if (target === null || target === undefined) {
      chart.$cx = undefined;
      return;
    }
    const { ctx, chartArea } = chart;
    const x = chart.$cx ?? target;
    ctx.save();
    ctx.strokeStyle = "rgba(148, 163, 184, 0.55)";
    ctx.setLineDash([4, 4]);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, chartArea.top);
    ctx.lineTo(x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
  afterDestroy(chart: any) {
    if (chart.$cxRaf) cancelAnimationFrame(chart.$cxRaf);
  },
};

export const PriceChart: React.FC<PriceChartProps> = ({ history, currencySymbol, stockEvents, unavailableStores }) => {
  const { themeConfig, backgroundColor, playClickSound } = useSettings();
  const { currency, ratesAsOf, ratesAreLive } = useCurrency();
  const isLightMode = isColorLight(backgroundColor);
  const [hoveredStore, setHoveredStore] = useState<string | null>(null);
  // Which store lines are drawn: by default the best-price line plus the 3 cheapest stores; the chips switch any store on or off.
  const [storeOverride, setStoreOverrideState] = useState<Record<string, boolean>>({});
  const overrideKey = typeof window !== "undefined" ? `ph_chart_stores:${window.location.pathname}` : "";
  useEffect(() => {
    // restore what the person chose on this product page (browser storage can be blocked: the chart then simply uses its defaults)
    try {
      const raw = window.sessionStorage.getItem(overrideKey);
      if (raw) setStoreOverrideState(JSON.parse(raw));
    } catch {
      /* no saved choice */
    }
  }, [overrideKey]);
  const setStoreOverride = (next: Record<string, boolean>) => {
    setStoreOverrideState(next);
    try {
      window.sessionStorage.setItem(overrideKey, JSON.stringify(next));
    } catch {
      /* not saved */
    }
  };
  const [showBest, setShowBest] = useState(false);      // off by default: a green "best price" line drawn over the stores made a store look like it changed colour
  const [timeRange, setTimeRange] = useState<"all" | "30d" | "7d" | "24h">("all");
  const [nowMs] = useState(() => Date.now()); // read once: reading the clock during render is impure

  // A store that says the item is unavailable now has no price to show: its line is not drawn (it is named under the chart instead).
  const safeHistory = useMemo(() => {
    const all = Array.isArray(history) ? history : [];
    const out = new Set(unavailableStores ?? []);
    const filtered = all.filter((h) => !out.has(h.store_name || "Retailer"));
    if (filtered.length < 3) return filtered;

    // Outlier protection: calculate median converted price and discard extreme anomalies.
    // Never mix raw foreign-currency prices with converted display-currency prices in the median.
    const hasConverted = filtered.some((h) => h.converted_price !== null && h.converted_price !== undefined);
    const validPrices = filtered
      .map((h) => (hasConverted ? h.converted_price : h.price))
      .filter((pr): pr is number => typeof pr === "number" && pr > 0)
      .sort((a, b) => a - b);
    if (validPrices.length < 3) return filtered;
    const median = validPrices[Math.floor(validPrices.length / 2)];
    return filtered.filter((h) => {
      const pr = hasConverted ? h.converted_price : h.price;
      if (typeof pr !== "number" || pr <= 0) return !hasConverted ? false : false;
      return pr <= median * 2.0 && pr >= median * 0.4;
    });
  }, [history, unavailableStores]);
  const hiddenOutliers = (() => {
    const out = new Set(unavailableStores ?? []);
    const all = (Array.isArray(history) ? history : []).filter((h) => !out.has(h.store_name || "Retailer"));
    return Math.max(0, all.length - safeHistory.length);
  })();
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

  // A store that says the item is unavailable right now (an open out-of-stock window) is never one of the cheapest: it goes after every store that can be bought from.
  const unavailableNowSet = useMemo(() => {
    const out = new Set<string>();
    outWindows.forEach((w, name) => {
      if (w.length > 0 && w[w.length - 1].until === Infinity) out.add(name);
    });
    return out;
  }, [outWindows]);
  const latestY = (n: string) => stores.get(n)!.points[stores.get(n)!.points.length - 1]?.y ?? Infinity;
  const storeNames = useMemo(
    () => Array.from(stores.keys()).sort((a, b) => Number(unavailableNowSet.has(a)) - Number(unavailableNowSet.has(b)) || latestY(a) - latestY(b)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [stores, unavailableNowSet],
  );
  const spotlightStore = hoveredStore;
  // The 3 cheapest stores that can be bought from are drawn next to the best-price line by default (so the chart stays readable); any other store is one chip click away.
  const CHEAPEST_COUNT = 3;
  const defaultShown = useMemo(() => {
    const buyable = storeNames.filter((n) => !unavailableNowSet.has(n));
    const lastRead = (n: string) => stores.get(n)!.points[stores.get(n)!.points.length - 1]?.x ?? 0;
    const recent = buyable.filter((n) => nowMs - lastRead(n) <= 48 * HOUR_MS);
    return new Set((recent.length ? recent : buyable).slice(0, CHEAPEST_COUNT));
  }, [storeNames, unavailableNowSet, stores, nowMs]);
  const [frozenDefault, setFrozenDefault] = useState<Set<string> | null>(null);
  useEffect(() => {
    if (!frozenDefault && defaultShown.size) setFrozenDefault(defaultShown);
  }, [defaultShown, frozenDefault]);
  const baseShown = frozenDefault ?? defaultShown;
  const isShown = (name: string) => storeOverride[name] ?? baseShown.has(name);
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
      // Dots are drawn where a price started or changed and at the last reading; confirmations of the same price are small so the chart is not a field of circles.
      data.forEach((d, i) => {
        d.key = i === 0 || i === data.length - 1 || d.y !== data[i - 1]?.y;
      });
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
      const color = colorOfStore(storeName, storeNames);
      const faded = hasAnySpotlight && !isSpotlighted;
      return {
        label: storeName,
        rawStoreName: storeName,
        data,
        borderColor: faded ? `${color}55` : color,
        backgroundColor: color,
        borderWidth: isSpotlighted ? 4.5 : 2.5,
        borderDash: [] as number[],
        pointBackgroundColor: faded ? `${color}55` : color,
        pointBorderColor: "#ffffff",
        pointBorderWidth: 1.5,
        pointRadius: (c: any) => (isSpotlighted ? 6 : c.raw?.key === false ? 0 : 4),
        pointHoverRadius: 9,
        tension: 0, // straight lines between real readings; no smoothing that could suggest prices between them
        spanGaps: false,
        fill: false,
      };
    });
    const markers = {
      label: "Out of stock",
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
    if (showBest && storeNames.length > 1) {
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
        bestData.push({ x: t, y: best.y, store: best.store, native: best.native, key: true });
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
      pointRadius: 4,
      pointHoverRadius: 8,
      tension: 0,
      spanGaps: false,
      fill: false,
    };
    return { lines: bestData.length ? [bestLine, ...lines] : lines, markers };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shownKey, showBest, storeNames, stores, outWindows, rangeStart, spotlightStore, themeConfig]);

  // Figures above the chart, all from real readings in the chosen time range.
  const summary = useMemo(() => {
    type Ext = { y: number; store: string; x: number };
    let lowest = null as Ext | null;
    let highest = null as Ext | null;
    let readings = 0;
    storeNames.forEach((n) => {
      const wins = outWindows.get(n) ?? [];
      for (const p of stores.get(n)!.points) {
        if (p.x < rangeStart) continue;
        if (wins.some((w) => p.x > w.from && p.x < w.until)) continue;
        readings += 1;
        if (!lowest || p.y < lowest.y) lowest = { y: p.y, store: n, x: p.x };
        if (!highest || p.y > highest.y) highest = { y: p.y, store: n, x: p.x };
      }
    });
    const buyable = storeNames.filter((n) => !unavailableNowSet.has(n));
    // "now" only counts a reading that is not old: a store last read months ago is not today's price. Without any recent reading the figure is shown as the last read, with its age.
    const lastX = (n: string) => stores.get(n)!.points[stores.get(n)!.points.length - 1]?.x ?? 0;
    const recent = buyable.filter((n) => nowMs - lastX(n) <= 48 * HOUR_MS);
    const nowStore = recent.length ? recent[0] : null; // storeNames is ordered by latest price
    const oldest = !nowStore && buyable.length ? buyable[0] : null;
    const ageDays = oldest ? Math.max(1, Math.round((nowMs - lastX(oldest)) / DAY_MS)) : 0;
    return { lowest, highest, readings, now: nowStore ? { store: nowStore, y: latestY(nowStore) } : null, last: oldest ? { store: oldest, y: latestY(oldest), ageDays } : null };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storeNames, stores, rangeStart, unavailableNowSet, nowMs, outWindows]);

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
      // Data never animates (pure, steady lines); only the hover does: the tooltip glides between readings and a point swells softly.
      animation: { duration: 0 },
      transitions: { active: { animation: { duration: 160, easing: "easeOutCubic" as const } } },
      interaction: { mode: "nearest" as const, axis: "xy" as const, intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          animation: { duration: 220, easing: "easeOutQuart" as const },
          position: "nearest" as const,
          caretPadding: 10,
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
    const dotColor = colorOfStore(storeName, storeNames);
    return (
      <button
        key={storeName}
        type="button"
        aria-pressed={shown}
        onMouseEnter={() => setHoveredStore(storeName)}
        onMouseLeave={() => setHoveredStore(null)}
        onClick={() => {
          playClickSound();
          setStoreOverride({ ...storeOverride, [storeName]: !shown });
        }}
        className={`apple-button inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-all ${
          isSpotlighted ? "bg-white/15 text-white border border-white/30 shadow-lg" : shown ? "bg-white/[0.06] text-zinc-200 border border-white/20 hover:text-white" : "bg-transparent text-zinc-500 border border-white/10 hover:text-white"
        }`}
      >
        <span className="w-3 h-3 rounded-full" style={{ backgroundColor: shown ? dotColor : "transparent", border: `2px solid ${dotColor}`, boxShadow: isSpotlighted ? `0 0 6px ${dotColor}` : "none" }} />
        <span className={`font-semibold ${shown ? "text-white" : ""}`}>{storeName}</span>
        {unavailableNow ? (
          <span className="font-mono text-[11px] text-rose-400">{outLabel(windows[windows.length - 1].status)}</span>
        ) : (
          <span className="font-mono text-[11px] opacity-80">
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
            {storeNames.length > 1 && (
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
            )}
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
              className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold transition-all ${timeRange === r.id ? "bg-white text-black shadow-sm" : "text-zinc-400 hover:text-white"}`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <dl className="mb-3 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
        {[
          summary.now ? { k: "Cheapest now", v: `${chartSymbol}${fmt2(summary.now.y)}`, sub: summary.now.store } : summary.last ? { k: "Cheapest, last read", v: `${chartSymbol}${fmt2(summary.last.y)}`, sub: `${summary.last.store}, ${summary.last.ageDays} days ago` } : { k: "Cheapest now", v: "None in stock", sub: "no store has it available" },
          { k: "Lowest read", v: summary.lowest ? `${chartSymbol}${fmt2(summary.lowest.y)}` : "-", sub: summary.lowest ? `${summary.lowest.store}, ${shortDate(summary.lowest.x, false)}` : "" },
          { k: "Highest read", v: summary.highest ? `${chartSymbol}${fmt2(summary.highest.y)}` : "-", sub: summary.highest ? `${summary.highest.store}, ${shortDate(summary.highest.x, false)}` : "" },
          { k: "Readings", v: String(summary.readings), sub: `from ${storeNames.length} store${storeNames.length === 1 ? "" : "s"}` },
        ].map((c) => (
          <div key={c.k} className="rounded-xl border border-white/10 bg-white/[0.03] px-3 py-2 min-w-0">
            <dt className="text-zinc-400">{c.k}</dt>
            <dd className="font-bold text-white tabular-nums text-sm">{c.v}</dd>
            <dd className="text-zinc-500 truncate">{c.sub}</dd>
          </div>
        ))}
      </dl>

      <div className="h-64 sm:h-72 w-full relative">
        <Line data={{ datasets: datasets as any }} options={options as any} plugins={[endLabels, crosshair]} aria-label="Price history chart: one line per store, from the recorded readings" role="img" />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-[11px] text-zinc-500">
        <span>
          Prices in {chartCurrency}
          {!nativeChartCurrency && ratesAreLive && ratesAsOf ? `, converted at the rates of ${new Date(ratesAsOf).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}` : ""}
          {!nativeChartCurrency && !ratesAreLive ? ", converted at approximate rates" : ""}.
        </span>
        {hiddenOutliers > 0 && <span className="text-amber-400">{hiddenOutliers} reading{hiddenOutliers === 1 ? "" : "s"} far from the other stores&apos; prices {hiddenOutliers === 1 ? "is" : "are"} left off this chart.</span>}
        <span>Each dot is a price the store showed when it was read; the line only joins the readings. Hover a point for the date and time it was read.</span>
        {hasMarkers && (
          <span className="inline-flex items-center gap-1 text-rose-400">
            <span aria-hidden>✕</span> the store stopped selling it here: its line is cut until it is available again
          </span>
        )}
      </div>
    </div>
  );
};
