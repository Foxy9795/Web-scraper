"use client";

import React, { useState, useMemo } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Line } from "react-chartjs-2";
import { PriceHistoryPoint } from "@/lib/api";
import { Sparkles, Layers } from "lucide-react";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { parseUTCDate } from "@/lib/dateUtils";

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

interface PriceChartProps {
  history: PriceHistoryPoint[];
  currencySymbol: string;
}

const STORE_PALETTE = [
  { stroke: "#38bdf8", fill: "rgba(56, 189, 248, 0.08)" }, // Sky Blue
  { stroke: "#a855f7", fill: "rgba(168, 85, 247, 0.08)" }, // Purple
  { stroke: "#f59e0b", fill: "rgba(245, 158, 11, 0.08)" }, // Amber
  { stroke: "#ec4899", fill: "rgba(236, 72, 153, 0.08)" }, // Pink
  { stroke: "#06b6d4", fill: "rgba(6, 182, 212, 0.08)" },  // Cyan
  { stroke: "#94a3b8", fill: "rgba(148, 163, 184, 0.08)" }, // Slate
];

export const PriceChart: React.FC<PriceChartProps> = ({
  history,
  currencySymbol,
}) => {
  const { themeConfig, backgroundColor, playClickSound } = useSettings();
  const { currency, convertPrice } = useCurrency();
  const isLightMode = isColorLight(backgroundColor);
  const [hoveredStore, setHoveredStore] = useState<string | null>(null);
  const [activeFilterStore, setActiveFilterStore] = useState<string | null>(null);
  const [timeRange, setTimeRange] = useState<"all" | "30d" | "7d" | "24h">("all");

  const safeHistory = useMemo(() => (Array.isArray(history) ? history : []), [history]);

  // A chart is drawn in one currency. When the readings all share a currency that has no exchange rate to the display currency, the chart is drawn
  // in that currency and labelled with it; readings are never plotted at an invented rate (and are left off when currencies are mixed).
  const nativeChartCurrency = useMemo(() => {
    const codes = new Set(safeHistory.map((h) => (h.currency || "USD").toUpperCase()));
    if (codes.size !== 1) return null;
    const only = Array.from(codes)[0];
    return convertPrice(1, only, currency) === null ? only : null;
  }, [safeHistory, convertPrice, currency]);
  const chartCurrency = nativeChartCurrency ?? currency;
  const chartSymbol = nativeChartCurrency ? getCurrencySymbol(nativeChartCurrency) : currencySymbol;

  // 1. Sort all history points chronologically
  const sorted = useMemo(() => {
    if (safeHistory.length === 0) return [];
    return [...safeHistory].sort(
      (a, b) => parseUTCDate(a.recorded_at).getTime() - parseUTCDate(b.recorded_at).getTime()
    );
  }, [safeHistory]);

  // The chart's clock, read once on mount (reading it during render is impure)
  const [nowMs] = useState(() => Date.now());

  // 2. Filter by selected time range
  const filteredHistory = useMemo(() => {
    if (timeRange === "all") return sorted;
    const now = nowMs;
    const rangeMs =
      timeRange === "24h"
        ? 24 * 3600 * 1000
        : timeRange === "7d"
        ? 7 * 24 * 3600 * 1000
        : 30 * 24 * 3600 * 1000;

    const filtered = sorted.filter(
      (h) => now - parseUTCDate(h.recorded_at).getTime() <= rangeMs
    );
    return filtered.length > 0 ? filtered : sorted;
  }, [sorted, timeRange, nowMs]);

  // 3. Extract unique timestamps coalesced by time window (15-min buckets)
  const timelineData = useMemo(() => {
    const allTimes = Array.from(
      new Set(filteredHistory.map((h) => h.recorded_at))
    ).sort((a, b) => parseUTCDate(a).getTime() - parseUTCDate(b).getTime());

    const coalescedMap = new Map<string, string>();
    const canonicalTimestamps: string[] = [];

    for (const t of allTimes) {
      const tMs = parseUTCDate(t).getTime();
      const lastCanonical = canonicalTimestamps[canonicalTimestamps.length - 1];
      if (lastCanonical && tMs - parseUTCDate(lastCanonical).getTime() <= 15 * 60 * 1000) {
        coalescedMap.set(t, lastCanonical);
      } else {
        canonicalTimestamps.push(t);
        coalescedMap.set(t, t);
      }
    }

    const dateCounts: { [key: string]: number } = {};
    for (const t of canonicalTimestamps) {
      const dStr = parseUTCDate(t).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
      });
      dateCounts[dStr] = (dateCounts[dStr] || 0) + 1;
    }

    const hasIntraDayScrapes = Object.values(dateCounts).some((count) => count > 1);
    const isShortSpan =
      canonicalTimestamps.length >= 2 &&
      parseUTCDate(canonicalTimestamps[canonicalTimestamps.length - 1]).getTime() -
        parseUTCDate(canonicalTimestamps[0]).getTime() <
        48 * 3600 * 1000;

    const labels = canonicalTimestamps.map((t) => {
      const d = parseUTCDate(t);
      if (hasIntraDayScrapes || isShortSpan) {
        const datePart = d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
        const timePart = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
        return `${datePart}, ${timePart}`;
      }
      return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    });

    return { rawTimestamps: canonicalTimestamps, coalescedMap, labels };
  }, [filteredHistory]);

  // 4. Group history by retailer
  const storeGroups = useMemo(() => {
    const groups: {
      [key: string]: {
        pointsByTime: Map<string, number>;
        isPrimary: boolean;
        latestPrice: number;
        currency: string;
      };
    } = {};

    for (const h of filteredHistory) {
      const sName = h.store_name || "Retailer";
      const canonicalTime = timelineData.coalescedMap.get(h.recorded_at) || h.recorded_at;
      const effectivePrice = convertPrice(h.price, h.currency || "USD", chartCurrency);
      // No exchange rate for this reading's currency: it cannot be drawn on a chart in the display currency (never plotted at an invented rate).
      if (effectivePrice === null) continue;
      if (!groups[sName]) {
        groups[sName] = {
          pointsByTime: new Map(),
          isPrimary: Boolean(h.is_primary),
          latestPrice: effectivePrice,
          currency: chartCurrency,
        };
      }
      groups[sName].pointsByTime.set(canonicalTime, effectivePrice);
      groups[sName].latestPrice = effectivePrice;
      if (h.is_primary) groups[sName].isPrimary = true;
    }

    const storeKeys = Object.keys(groups);
    const hasPrimary = storeKeys.some((k) => groups[k].isPrimary);
    if (!hasPrimary && storeKeys.length > 0) {
      groups[storeKeys[0]].isPrimary = true;
    }

    return groups;
  }, [filteredHistory, timelineData, convertPrice, chartCurrency]);

  const storeNames = Object.keys(storeGroups);
  const spotlightStore = hoveredStore || activeFilterStore;

  // 5. Build Chart.js Datasets with forward price propagation
  const datasets = useMemo(() => {
    let colorIdx = 0;
    const { rawTimestamps } = timelineData;

    return storeNames.map((storeName) => {
      const group = storeGroups[storeName];
      const isPrimary = group.isPrimary;
      const isSpotlighted = spotlightStore === storeName;
      const hasAnySpotlight = spotlightStore !== null;

      let strokeColor: string;
      let fillColor: string;
      let borderWidth: number;
      let borderDash: number[];
      let pointRadius: number;
      let pointHoverRadius: number;
      let fill: boolean;

      if (isPrimary) {
        const primaryColor = themeConfig.primaryColor || "#10b981";
        strokeColor = hasAnySpotlight && !isSpotlighted ? "rgba(16, 185, 129, 0.25)" : primaryColor;
        fillColor = hasAnySpotlight && !isSpotlighted ? "rgba(16, 185, 129, 0.02)" : "rgba(16, 185, 129, 0.12)";
        borderWidth = isSpotlighted ? 4.5 : 3.5;
        borderDash = [];
        pointRadius = isSpotlighted ? 7 : 5;
        pointHoverRadius = 10;
        fill = true;
      } else {
        const palette = STORE_PALETTE[colorIdx % STORE_PALETTE.length];
        colorIdx++;

        if (isSpotlighted) {
          strokeColor = palette.stroke;
          fillColor = palette.fill;
          borderWidth = 3.5;
          borderDash = [];
          pointRadius = 6;
          pointHoverRadius = 10;
          fill = true;
        } else if (hasAnySpotlight) {
          strokeColor = "rgba(148, 163, 184, 0.15)";
          fillColor = "transparent";
          borderWidth = 1.2;
          borderDash = [4, 4];
          pointRadius = 1.5;
          pointHoverRadius = 4;
          fill = false;
        } else {
          strokeColor = palette.stroke;
          fillColor = palette.fill;
          borderWidth = 2;
          borderDash = [5, 4];
          pointRadius = 3.5;
          pointHoverRadius = 7;
          fill = false;
        }
      }

      // Map across every timestamp point, carrying forward known price
      let lastKnownPrice = group.latestPrice;
      const data = rawTimestamps.map((t) => {
        if (group.pointsByTime.has(t)) {
          lastKnownPrice = group.pointsByTime.get(t)!;
        }
        return lastKnownPrice;
      });

      return {
        label: isPrimary ? `★ ${storeName} (Tracked)` : storeName,
        rawStoreName: storeName,
        data,
        borderColor: strokeColor,
        backgroundColor: fillColor,
        borderWidth,
        borderDash,
        pointBackgroundColor: strokeColor,
        pointBorderColor: "#ffffff",
        pointBorderWidth: isPrimary || isSpotlighted ? 2 : 1,
        pointRadius,
        pointHoverRadius,
        cubicInterpolationMode: "monotone" as const,
        fill,
      };
    });
  }, [storeGroups, storeNames, timelineData, spotlightStore, themeConfig]);

  // Handle single data point case gracefully
  const finalChartData = useMemo(() => {
    if (timelineData.labels.length === 1) {
      return {
        labels: ["Initial Scrape", "Current"],
        datasets: datasets.map((d) => ({
          ...d,
          data: [d.data[0], d.data[0]],
        })),
      };
    }
    return {
      labels: timelineData.labels,
      datasets,
    };
  }, [timelineData, datasets]);

  // Chart.js Options memoized with hardware-accelerated nearest XY hover
  const options = useMemo(() => ({
    responsive: true,
    maintainAspectRatio: false,
    animation: {
      duration: 300,
      easing: "easeOutQuart" as const,
    },
    elements: {
      line: {
        cubicInterpolationMode: "monotone" as const,
      },
    },
    interaction: {
      mode: "nearest" as const,
      axis: "xy" as const,
      intersect: false,
    },
    plugins: {
      legend: {
        display: false,
      },
      tooltip: {
        backgroundColor: isLightMode ? "rgba(255, 255, 255, 0.98)" : "rgba(10, 14, 23, 0.96)",
        titleColor: isLightMode ? "#09090b" : "#ffffff",
        bodyColor: isLightMode ? "#0284c7" : "#38bdf8",
        borderColor: isLightMode ? "rgba(0, 0, 0, 0.12)" : "rgba(255, 255, 255, 0.16)",
        borderWidth: 1,
        padding: 12,
        cornerRadius: 14,
        displayColors: true,
        usePointStyle: true,
        titleFont: { size: 12, weight: "bold" as const, family: "-apple-system, sans-serif" },
        bodyFont: { size: 13, weight: "bold" as const, family: "-apple-system, sans-serif" },
        footerFont: { size: 10, weight: "normal" as const, family: "-apple-system, sans-serif" },
        footerColor: isLightMode ? "#64748b" : "#94a3b8",
        filter: () => true,
        callbacks: {
          title: (items: any[]) => {
            if (items.length > 0) {
              const datasetLabel = items[0].dataset.label || "Retailer";
              return `${datasetLabel}`;
            }
            return "";
          },
          label: (context: any) => {
            const val =
              context.parsed.y !== null
                ? `${chartSymbol}${context.parsed.y.toFixed(2)}`
                : "N/A";
            return ` ${val}`;
          },
          footer: (items: any[]) => {
            if (items.length > 0) {
              return `Recorded: ${items[0].label}`;
            }
            return "";
          },
        },
      },
    },
    scales: {
      x: {
        grid: { color: isLightMode ? "rgba(0, 0, 0, 0.05)" : "rgba(255, 255, 255, 0.03)" },
        ticks: {
          color: isLightMode ? "#475569" : "#64748b",
          font: { size: 10, family: "-apple-system, sans-serif" },
          maxRotation: 45,
          minRotation: 0,
        },
      },
      y: {
        grid: { color: isLightMode ? "rgba(0, 0, 0, 0.05)" : "rgba(255, 255, 255, 0.03)" },
        ticks: {
          color: isLightMode ? "#475569" : "#64748b",
          font: { size: 11, family: "-apple-system, sans-serif" },
          callback: (value: any) => `${chartSymbol}${value}`,
        },
      },
    },
  }), [isLightMode, chartSymbol]);

  if (safeHistory.length === 0) {
    return (
      <div className="h-64 flex items-center justify-center border border-dashed border-white/10 rounded-2xl bg-white/[0.01] text-zinc-500 text-xs font-mono">
        No live price history recorded yet for this product.
      </div>
    );
  }

  return (
    <div className="w-full">
      {/* Top Controls: Range Selector & Store Filters */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mb-4">
        {/* Retailer Spotlight Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() => {
              playClickSound();
              setActiveFilterStore(null);
              setHoveredStore(null);
            }}
            className={`apple-button inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium transition-all ${
              spotlightStore === null
                ? `${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`
                : "bg-white/[0.03] text-zinc-400 border border-white/5 hover:text-white"
            }`}
          >
            <Layers className="w-3 h-3" />
            <span>All Stores ({storeNames.length})</span>
          </button>

          {storeNames.map((storeName, idx) => {
            const group = storeGroups[storeName];
            const isPrimary = group.isPrimary;
            const isSpotlighted = spotlightStore === storeName;
            const palette =
              STORE_PALETTE[(idx - (isPrimary ? 0 : 1)) % STORE_PALETTE.length] ||
              STORE_PALETTE[0];
            const dotColor = isPrimary
              ? themeConfig.primaryColor || "#10b981"
              : palette.stroke;

            return (
              <button
                key={storeName}
                onMouseEnter={() => setHoveredStore(storeName)}
                onMouseLeave={() => setHoveredStore(null)}
                onClick={() => {
                  playClickSound();
                  setActiveFilterStore(
                    activeFilterStore === storeName ? null : storeName
                  );
                }}
                className={`apple-button inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-all ${
                  isSpotlighted
                    ? "bg-white/15 text-white border border-white/30 shadow-lg scale-105"
                    : isPrimary
                    ? "bg-emerald-950/40 text-emerald-300 border border-emerald-500/30 hover:border-emerald-400"
                    : "bg-white/[0.03] text-zinc-400 border border-white/5 hover:text-zinc-200"
                }`}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full"
                  style={{
                    backgroundColor: dotColor,
                    boxShadow: isSpotlighted ? `0 0 6px ${dotColor}` : "none",
                  }}
                />
                <span className={isPrimary ? "font-bold text-white" : ""}>
                  {isPrimary ? `★ ${storeName}` : storeName}
                </span>
                <span className="font-mono text-[10px] opacity-80">
                  {chartSymbol}
                  {typeof group.latestPrice === "number" ? group.latestPrice.toFixed(2) : "0.00"}
                </span>
              </button>
            );
          })}
        </div>

        {/* Time Range Filter Pills */}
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
              className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold transition-all ${
                timeRange === r.id
                  ? "bg-white text-black shadow-sm"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {/* Chart Canvas */}
      <div className="h-64 sm:h-72 w-full relative">
        <Line data={finalChartData} options={options} />
      </div>
    </div>
  );
};
