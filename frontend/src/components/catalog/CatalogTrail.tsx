"use client";

import React, { useMemo } from "react";
import Link from "next/link";
import { CatalogRow, TONE_CLASSES, TONE_STROKE, changeLabel, sparkPoints } from "./useCatalogRows";

const RIDGE_FILLS = ["#2C2A63", "#43347A", "#6D3F84", "#A64F83", "#D8647A", "#F09A6B"];
const W = 1240;
const H = 330;

function shortName(title: string): string {
  const t = title.replace(/\s+/g, " ").trim();
  return t.length > 22 ? `${t.slice(0, 21)}…` : t;
}

/** Trail: every product's recent history drawn as a mountain ridgeline (each relative to where it started), then one "trail" row per product. */
export function CatalogTrail({ rows }: { rows: CatalogRow[] }) {
  const ridges = useMemo(() => {
    const series = rows.filter((r) => r.history.length >= 2).slice(0, 6);
    if (series.length === 0) return [];
    const idx = series.map((r) => r.history.map((v) => v / r.history[0]));
    const all = idx.flat();
    const gmin = Math.min(...all);
    const gspan = Math.max(...all) - gmin || 1;
    const built = series.map((r, i) => {
      const base = 110 + i * 32;
      const ys = idx[i].map((v) => base + (1 - (v - gmin) / gspan) * 90);
      const xs = ys.map((_, k) => (k * W) / (ys.length - 1));
      const line = xs.map((x, k) => `${x.toFixed(0)},${ys[k].toFixed(0)}`).join(" ");
      return {
        id: r.id,
        poly: `${line} ${W},${H} 0,${H}`,
        fill: RIDGE_FILLS[i % RIDGE_FILLS.length],
        ty: ys[ys.length - 1] - 10,
        tag: `${shortName(r.title)} ${r.tone === "flat" || r.tone === "none" ? "" : `${r.pct < 0 ? "-" : "+"}${Math.abs(r.pct).toFixed(1)}%`}`.trim(),
      };
    });
    // Keep the labels apart: two ridges that end at nearly the same height used to print their names on top of each other.
    const byY = [...built].sort((a, b) => a.ty - b.ty);
    for (let i = 1; i < byY.length; i++) if (byY[i].ty - byY[i - 1].ty < 18) byY[i].ty = byY[i - 1].ty + 18;
    return built;
  }, [rows]);

  return (
    <section aria-label="Tracked products as trails" className="flex flex-col gap-5">
      {ridges.length > 0 && (
        <div className="rounded-3xl overflow-hidden" style={{ background: "linear-gradient(180deg, #1B1B3A 0%, #3E2A66 48%, #C8627A 82%, #E8845C 100%)" }}>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Price histories drawn as mountain ridgelines, each relative to its first recorded price" className="block h-auto">
            {ridges.map((r) => <polygon key={r.id} points={r.poly} fill={r.fill} />)}
            {ridges.map((r) => (
              <text key={`t${r.id}`} x={W - 10} y={r.ty} textAnchor="end" fontSize="14" fontWeight="700" fill="#fff" stroke="#1B1B3A" strokeWidth="4" paintOrder="stroke" strokeLinejoin="round">{r.tag}</text>
            ))}
          </svg>
        </div>
      )}

      <div className="flex flex-col gap-3">
        {rows.map((r) => {
          return (
            <Link
              key={r.id}
              href={`/products/${r.id}`}
              className="rounded-3xl px-5 py-4 bg-[var(--surface)] border border-[var(--border)] hover:border-[var(--accent)] transition-colors flex flex-wrap items-center gap-x-6 gap-y-3"
            >
              <div className="flex-1 min-w-[220px]">
                <div className="text-base sm:text-lg font-bold text-[var(--foreground)] leading-snug line-clamp-2">{r.title}</div>
                <div className="text-xs text-[var(--foreground-muted)] mt-0.5">{r.store}{r.isLow ? " · lowest in 90 days" : ""}</div>
              </div>
              {r.history.length >= 2 && (
                <svg viewBox="0 0 220 64" width="220" height="64" role="img" aria-label="Recent price history" className="max-w-full">
                  <polygon points={`${sparkPoints(r.history, 220, 64, 4)} 216,64 4,64`} fill={TONE_STROKE[r.tone]} fillOpacity="0.18" />
                  <polyline points={sparkPoints(r.history, 220, 64, 4)} fill="none" stroke={TONE_STROKE[r.tone]} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
              <div className="text-right min-w-[130px]">
                <div className={`font-black tabular-nums tracking-tight text-[var(--foreground)] ${r.price > 0 ? "text-2xl sm:text-3xl" : "text-lg"}`}>{r.priceText}</div>
                <span className={`inline-block mt-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${TONE_CLASSES[r.tone]}`}>{changeLabel(r.pct, r.tone)}</span>
              </div>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
