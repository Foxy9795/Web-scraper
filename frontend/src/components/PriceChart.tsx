"use client";

import React, { useState, useMemo } from "react";
import {
  Chart as ChartJS,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Filler,
} from "chart.js";
import { Line } from "react-chartjs-2";
import { PriceHistoryPoint } from "@/lib/api";
import { Layers } from "lucide-react";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { parseReadingTime } from "@/lib/priceEvidence";
import { chartThemeFor, withAlpha } from "@/lib/chartTheme";

ChartJS.register(LinearScale, PointElement, LineElement, Tooltip, Filler);

interface PriceChartProps {
  history: PriceHistoryPoint[];
  currencySymbol: string;
}

type Range = "all" | "30d" | "7d" | "24h";
const RANGES: { id: Range; label: string; ms: number | null }[] = [
  { id: "all", label: "All time", ms: null },
  { id: "30d", label: "30 days", ms: 30 * 86_400_000 },
  { id: "7d", label: "7 days", ms: 7 * 86_400_000 },
  { id: "24h", label: "24 hours", ms: 86_400_000 },
];

interface Reading {
  store: string;
  t: number;
  price: number;
  primary: boolean;
}

function prefersReducedMotion(): boolean {
  try {
    return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

/**
 * Price history, one line per store. Every point is a reading the store actually returned at the time it was read: lines are drawn between
 * readings only (no carried-forward prices), the time axis is to scale, and readings in a currency with no exchange rate are left off
 * and counted, never plotted at an invented rate. Colours come from the active theme (lib/chartTheme.ts).
 */
export const PriceChart: React.FC<PriceChartProps> = ({ history, currencySymbol }) => {
  const { theme, themeConfig, backgroundColor, playClickSound, animationStyle } = useSettings();
  const { currency, convertPrice } = useCurrency();
  const ct = chartThemeFor(theme, themeConfig.primaryColor, isColorLight(backgroundColor));
  const [hoveredStore, setHoveredStore] = useState<string | null>(null);
  const [activeFilterStore, setActiveFilterStore] = useState<string | null>(null);
  const [range, setRange] = useState<Range>("all");
  const [reduceMotion] = useState(() => prefersReducedMotion());
  // The chart's clock, read once on mount (reading it during render is impure)
  const [nowMs] = useState(() => Date.now());

  const safeHistory = useMemo(() => (Array.isArray(history) ? history : []), [history]);

  // A chart is drawn in one currency. When the readings all share a currency with no exchange rate to the display currency, the chart is
  // drawn in that currency and labelled with it.
  const nativeChartCurrency = useMemo(() => {
    const codes = new Set(safeHistory.map((h) => (h.currency || "USD").toUpperCase()));
    if (codes.size !== 1) return null;
    const only = Array.from(codes)[0];
    return convertPrice(1, only, currency) === null ? only : null;
  }, [safeHistory, convertPrice, currency]);
  const chartCurrency = nativeChartCurrency ?? currency;
  const chartSymbol = nativeChartCurrency ? getCurrencySymbol(nativeChartCurrency) : currencySymbol;

  const { readings, leftOff } = useMemo(() => {
    const out: Reading[] = [];
    let skipped = 0;
    for (const h of safeHistory) {
      const when = parseReadingTime(h.recorded_at);
      const price = convertPrice(h.price, h.currency || "USD", chartCurrency);
      if (!when || price === null || !(price > 0)) {
        skipped += 1;
        continue;
      }
      out.push({ store: h.store_name || "Retailer", t: when.getTime(), price, primary: Boolean(h.is_primary) });
    }
    out.sort((a, b) => a.t - b.t);
    return { readings: out, leftOff: skipped };
  }, [safeHistory, convertPrice, chartCurrency]);

  const rangeMs = RANGES.find((r) => r.id === range)?.ms ?? null;
  const visible = useMemo(() => (rangeMs === null ? readings : readings.filter((r) => nowMs - r.t <= rangeMs)), [readings, rangeMs, nowMs]);

  const stores = useMemo(() => {
    const map = new Map<string, { primary: boolean; latest: number; count: number }>();
    for (const r of visible) {
      const cur = map.get(r.store) ?? { primary: false, latest: r.price, count: 0 };
      cur.latest = r.price;
      cur.count += 1;
      if (r.primary) cur.primary = true;
      map.set(r.store, cur);
    }
    const names = Array.from(map.keys());
    if (names.length > 0 && !names.some((n) => map.get(n)!.primary)) map.get(names[0])!.primary = true;
    return map;
  }, [visible]);
  const storeNames = Array.from(stores.keys());
  const spotlight = hoveredStore || activeFilterStore;

  const spanMs = visible.length > 1 ? visible[visible.length - 1].t - visible[0].t : 0;
  const withTime = spanMs < 2 * 86_400_000;
  const fmt = (ms: number, long = false) => {
    const d = new Date(ms);
    const date = d.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(long ? { year: "numeric" as const } : {}) });
    return withTime || long ? `${date}, ${d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}` : date;
  };

  const colorFor = (name: string): string => {
    const s = stores.get(name);
    if (s?.primary) return ct.accent;
    const others = storeNames.filter((n) => !stores.get(n)!.primary);
    return ct.series[others.indexOf(name) % ct.series.length] ?? ct.series[0];
  };

  const data = useMemo(
    () => ({
      datasets: storeNames.map((name) => {
        const s = stores.get(name)!;
        const color = colorFor(name);
        const dim = spotlight !== null && spotlight !== name;
        return {
          label: name,
          data: visible.filter((r) => r.store === name).map((r) => ({ x: r.t, y: r.price })),
          borderColor: dim ? withAlpha(color, 0.25) : color,
          backgroundColor: withAlpha(color, 0.14),
          borderWidth: s.primary ? 3 : 2,
          borderDash: s.primary ? [] : [6, 4],
          pointRadius: s.count === 1 ? 5 : s.primary ? 4 : 3,
          pointHoverRadius: 7,
          pointBackgroundColor: dim ? withAlpha(color, 0.25) : color,
          pointBorderColor: ct.pointBorder,
          pointBorderWidth: 1.5,
          fill: s.primary && !dim,
          tension: 0,
          spanGaps: true,
        };
      }),
    }),
    // colorFor and ct are derived from stores/theme, which are already listed
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [stores, visible, spotlight, theme],
  );

  const options = useMemo(
    () => ({
      responsive: true,
      maintainAspectRatio: false,
      animation: animationStyle === "reduced" || reduceMotion ? (false as const) : { duration: 300 },
      interaction: { mode: "nearest" as const, axis: "xy" as const, intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: ct.tooltipBg,
          titleColor: ct.tooltipText,
          bodyColor: ct.tooltipBody,
          footerColor: ct.tooltipBody,
          borderColor: ct.tooltipBorder,
          borderWidth: 1,
          padding: 12,
          cornerRadius: 12,
          usePointStyle: true,
          callbacks: {
            title: (items: any[]) => (items.length ? String(items[0].dataset.label || "Retailer") : ""),
            label: (c: any) => ` ${chartSymbol}${Number(c.parsed.y).toFixed(2)}`,
            footer: (items: any[]) => (items.length ? `Read ${fmt(items[0].parsed.x, true)}` : ""),
          },
        },
      },
      scales: {
        x: {
          type: "linear" as const,
          bounds: "data" as const,
          grid: { color: ct.grid },
          ticks: { color: ct.text, maxTicksLimit: 6, maxRotation: 0, font: { size: 11 }, callback: (v: any) => fmt(Number(v)) },
          border: { color: ct.grid },
        },
        y: {
          grid: { color: ct.grid },
          ticks: { color: ct.text, font: { size: 11 }, callback: (v: any) => `${chartSymbol}${v}` },
          border: { color: ct.grid },
        },
      },
    }),
    // fmt depends only on withTime
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ct.accent, ct.grid, ct.text, ct.tooltipBg, ct.tooltipText, chartSymbol, withTime, animationStyle, reduceMotion],
  );

  if (safeHistory.length === 0) {
    return (
      <div className="min-h-40 flex items-center justify-center text-center px-4 py-8 border border-dashed border-[var(--border)] rounded-2xl text-[var(--foreground-muted)] text-sm">
        No price readings yet for this product. The chart appears after the first one.
      </div>
    );
  }

  const summary = `Price history chart. ${visible.length} readings from ${storeNames.length} ${storeNames.length === 1 ? "store" : "stores"}${
    visible.length ? `, from ${fmt(visible[0].t, true)} to ${fmt(visible[visible.length - 1].t, true)}` : ""
  }. The readings are also listed below the chart.`;

  return (
    <div className="w-full">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Show one store">
          <button
            type="button"
            aria-pressed={spotlight === null}
            onClick={() => {
              playClickSound();
              setActiveFilterStore(null);
              setHoveredStore(null);
            }}
            className={`pd-chip ${spotlight === null ? "pd-chip--accent" : "pd-chip--flat"} min-h-8 cursor-pointer`}
          >
            <Layers className="w-3 h-3" aria-hidden="true" />
            <span>All stores ({storeNames.length})</span>
          </button>
          {storeNames.map((name) => {
            const s = stores.get(name)!;
            const on = spotlight === name;
            return (
              <button
                key={name}
                type="button"
                aria-pressed={activeFilterStore === name}
                onMouseEnter={() => setHoveredStore(name)}
                onMouseLeave={() => setHoveredStore(null)}
                onClick={() => {
                  playClickSound();
                  setActiveFilterStore(activeFilterStore === name ? null : name);
                }}
                className={`pd-chip ${on ? "pd-chip--accent" : "pd-chip--flat"} min-h-8 cursor-pointer`}
              >
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: colorFor(name) }} aria-hidden="true" />
                <span className="text-[var(--foreground)]">{name}</span>
                <span className="font-mono text-[11px] text-[var(--foreground-muted)]">
                  {chartSymbol}
                  {s.latest.toFixed(2)}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-1 p-1 rounded-full bg-[var(--surface-elevated)] border border-[var(--border)] self-start lg:self-auto" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              aria-pressed={range === r.id}
              onClick={() => {
                playClickSound();
                setRange(r.id);
              }}
              className={`px-3 min-h-8 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                range === r.id ? "bg-[var(--accent)] text-[var(--on-accent)]" : "text-[var(--foreground-muted)] hover:text-[var(--foreground)]"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <div className="min-h-48 flex flex-col items-center justify-center gap-3 text-center px-4 py-8 border border-dashed border-[var(--border)] rounded-2xl text-[var(--foreground-muted)] text-sm">
          <p>No readings in the last {RANGES.find((r) => r.id === range)?.label.toLowerCase()}.</p>
          <button type="button" className="pd-btn-quiet" onClick={() => setRange("all")}>
            Show all time
          </button>
        </div>
      ) : (
        <div className="h-60 sm:h-72 w-full relative" role="img" aria-label={summary}>
          <Line data={data} options={options as any} />
        </div>
      )}

      {leftOff > 0 && (
        <p className="mt-3 text-xs text-[var(--foreground-muted)]">
          {leftOff} {leftOff === 1 ? "reading is" : "readings are"} not drawn: {leftOff === 1 ? "its" : "their"} currency has no exchange rate to {chartCurrency}, and PriceHound does not guess one.
        </p>
      )}

      {visible.length > 0 && (
        <details className="pd-details mt-4 rounded-2xl border border-[var(--border)] bg-[var(--surface-elevated)]">
          <summary className="px-4 py-3 text-sm font-semibold text-[var(--foreground)] flex items-center justify-between">
            <span>Readings as a list ({visible.length})</span>
            <span aria-hidden="true" className="text-[var(--foreground-muted)]">+</span>
          </summary>
          <div className="pd-scroll-x max-h-72 overflow-y-auto px-4 pb-3">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Every reading drawn on the chart, newest first</caption>
              <thead>
                <tr className="text-xs uppercase tracking-wide text-[var(--foreground-muted)]">
                  <th scope="col" className="py-2 pr-4 font-semibold">Read</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Store</th>
                  <th scope="col" className="py-2 text-right font-semibold">Price</th>
                </tr>
              </thead>
              <tbody>
                {[...visible].reverse().map((r, i) => (
                  <tr key={`${r.store}-${r.t}-${i}`} className="border-t border-[var(--border)]">
                    <td className="py-2 pr-4 text-[var(--foreground-muted)] whitespace-nowrap">{fmt(r.t, true)}</td>
                    <td className="py-2 pr-4 text-[var(--foreground)]">{r.store}</td>
                    <td className="py-2 text-right tabular-nums font-semibold text-[var(--foreground)]">
                      {chartSymbol}
                      {r.price.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
};
