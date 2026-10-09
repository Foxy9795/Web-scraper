"use client";

import React, { useMemo } from "react";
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
import { TrendingDown, Calendar, DollarSign, Sparkles, Clock, ArrowRight } from "lucide-react";
import { DepreciationData } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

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

interface DepreciationTCOChartProps {
  data: DepreciationData;
  currencySymbol: string;
}

export const DepreciationTCOChart: React.FC<DepreciationTCOChartProps> = ({
  data,
  currencySymbol,
}) => {
  const { themeConfig, backgroundColor } = useSettings();

  const labels = useMemo(() => data.timeline.map((t) => t.label), [data]);
  const resaleValues = useMemo(() => data.timeline.map((t) => t.resale_value), [data]);
  const costPerMonthValues = useMemo(() => data.timeline.map((t) => t.cost_per_month), [data]);

  const chartData = useMemo(() => {
    return {
      labels,
      datasets: [
        {
          label: "Projected Resale Value",
          data: resaleValues,
          borderColor: "#10b981", // Emerald
          backgroundColor: "rgba(16, 185, 129, 0.12)",
          borderWidth: 2.5,
          fill: true,
          tension: 0.35,
          pointRadius: 4,
          pointHoverRadius: 6,
          pointBackgroundColor: "#10b981",
        },
      ],
    };
  }, [labels, resaleValues]);

  const chartOptions: any = useMemo(() => {
    return {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "rgba(15, 23, 42, 0.95)",
          titleColor: "#ffffff",
          bodyColor: "#94a3b8",
          borderColor: "rgba(255, 255, 255, 0.15)",
          borderWidth: 1,
          padding: 10,
          cornerRadius: 10,
          callbacks: {
            label: (ctx: any) => ` Resale Value: ${currencySymbol}${ctx.parsed.y.toFixed(2)}`,
            footer: (items: any[]) => {
              if (items.length > 0) {
                const idx = items[0].dataIndex;
                const point = data.timeline[idx];
                if (point && point.month > 0) {
                  return `Cost of Ownership: ${currencySymbol}${point.cost_per_month.toFixed(2)} / month (${point.retained_pct}% retained)`;
                }
              }
              return "";
            },
          },
        },
      },
      scales: {
        x: {
          grid: { color: "rgba(255, 255, 255, 0.04)" },
          ticks: { color: "#64748b", font: { size: 10 } },
        },
        y: {
          grid: { color: "rgba(255, 255, 255, 0.04)" },
          ticks: {
            color: "#64748b",
            font: { size: 10 },
            callback: (v: any) => `${currencySymbol}${v}`,
          },
        },
      },
    };
  }, [currencySymbol, data.timeline]);

  return (
    <div className="space-y-5">
      {/* Top Banner */}
      <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-emerald-500/10 via-teal-500/5 to-transparent border border-emerald-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="p-3 rounded-2xl bg-emerald-500/20 text-emerald-400 border border-emerald-500/40">
            <TrendingDown className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-emerald-400">Total Cost of Ownership & Depreciation</span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                {data.category_model}
              </span>
            </div>
            <h4 className="text-sm sm:text-base font-bold text-white mt-0.5">
              Optimal Resale Exit: <strong className="text-emerald-400">Month {data.optimal_exit_month}</strong>
            </h4>
            <p className="text-xs text-zinc-300 mt-1">
              {data.exit_recommendation}
            </p>
          </div>
        </div>

        <div className="flex flex-col items-end shrink-0 pl-2">
          <span className="text-[10px] font-medium uppercase tracking-wider text-zinc-400">1-Year Real Net Cost</span>
          <span className="text-lg sm:text-xl font-black text-emerald-400 font-mono">
            {currencySymbol}{data.one_year_cost_per_month.toFixed(2)} <span className="text-xs font-normal text-zinc-400">/ mo</span>
          </span>
        </div>
      </div>

      {/* 2-Column Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10">
          <span className="text-[10px] uppercase font-bold text-zinc-400 block mb-1">Purchase Price</span>
          <span className="text-base sm:text-lg font-black text-white font-mono">
            {currencySymbol}{data.purchase_price.toFixed(2)}
          </span>
        </div>
        <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10">
          <span className="text-[10px] uppercase font-bold text-zinc-400 block mb-1">12-Mo Resale Value</span>
          <span className="text-base sm:text-lg font-black text-emerald-400 font-mono">
            {currencySymbol}{data.one_year_resale_value.toFixed(2)}
          </span>
        </div>
        <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10">
          <span className="text-[10px] uppercase font-bold text-zinc-400 block mb-1">24-Mo Resale Value</span>
          <span className="text-base sm:text-lg font-black text-teal-400 font-mono">
            {currencySymbol}{data.two_year_resale_value.toFixed(2)}
          </span>
        </div>
        <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10">
          <span className="text-[10px] uppercase font-bold text-zinc-400 block mb-1">24-Mo Cost of Use</span>
          <span className="text-base sm:text-lg font-black text-white font-mono">
            {currencySymbol}{data.two_year_cost_per_month.toFixed(2)} <span className="text-[10px] text-zinc-400">/mo</span>
          </span>
        </div>
      </div>

      {/* Depreciation Curve Chart */}
      <div className="p-4 rounded-2xl bg-black/40 border border-white/10">
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-emerald-400" />
            36-Month Secondary Market Value Retention Curve
          </span>
          <span className="text-[10px] text-zinc-400 font-mono">Hover points for monthly TCO cost</span>
        </div>
        <div className="h-52 w-full">
          <Line data={chartData} options={chartOptions} />
        </div>
        <p className="mt-3 text-[11px] text-zinc-400 leading-snug">
          Estimate: based on typical resale retention for this kind of product, not on tracked resale prices. Real resale value varies with condition and demand.
        </p>
      </div>
    </div>
  );
};
