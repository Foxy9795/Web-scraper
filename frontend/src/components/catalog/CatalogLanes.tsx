"use client";

import React from "react";
import Link from "next/link";
import { CatalogRow, Tone, TONE_CLASSES, TONE_STROKE, changeLabel, sparkPoints } from "./useCatalogRows";

const LANES: { tone: Tone; title: string; help: string; dot: string }[] = [
  { tone: "down", title: "Cheaper now", help: "Lower than when it was first recorded", dot: "bg-emerald-500" },
  { tone: "flat", title: "Holding steady", help: "No change in the recent history", dot: "bg-indigo-500" },
  { tone: "up", title: "Pricier now", help: "Higher than when it was first recorded", dot: "bg-rose-500" },
  { tone: "none", title: "Too new to compare", help: "Fewer than 2 readings so far", dot: "bg-zinc-400" },
];

/** Lanes: every tracked product sorted by what its price has done, so the answer to "what got cheaper?" is the first column. */
export function CatalogLanes({ rows }: { rows: CatalogRow[] }) {
  const hasNew = rows.some((r) => r.tone === "none");
  const lanes = hasNew ? LANES : LANES.filter((l) => l.tone !== "none");
  return (
    <div className={`grid grid-cols-1 ${hasNew ? "lg:grid-cols-2 xl:grid-cols-4" : "lg:grid-cols-3"} gap-5 items-start`} role="group" aria-label="Tracked products by price movement">
      {lanes.map((lane) => {
        const items = rows.filter((r) => r.tone === lane.tone);
        return (
          <section key={lane.tone} className="rounded-3xl p-4 border border-[var(--border)] bg-[var(--surface)] flex flex-col gap-3 min-w-0">
            <header className="flex items-center gap-2.5">
              <span className={`w-3 h-3 rounded-full ${lane.dot}`} aria-hidden="true" />
              <h2 className="text-base font-bold text-[var(--foreground)]">{lane.title}</h2>
              <span className="ml-auto text-sm font-bold tabular-nums text-[var(--foreground)]">{items.length}</span>
            </header>
            <p className="text-xs text-[var(--foreground-muted)] -mt-1">{lane.help}</p>
            {items.length === 0 && <p className="text-sm text-[var(--foreground-muted)] py-6 text-center">Nothing here right now.</p>}
            {items.map((r) => (
              <Link
                key={r.id}
                href={`/products/${r.id}`}
                className="rounded-2xl p-4 bg-[var(--surface-elevated)] border border-[var(--border)] hover:border-[var(--accent)] transition-colors flex flex-col gap-2 min-w-0"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[var(--foreground-muted)] truncate">{r.store}</span>
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold whitespace-nowrap ${TONE_CLASSES[r.tone]}`}>{changeLabel(r.pct, r.tone)}</span>
                </div>
                <div className="text-sm font-bold leading-snug text-[var(--foreground)] line-clamp-2">{r.title}</div>
                <div className="flex items-end justify-between gap-3">
                  <div className={`font-black tabular-nums tracking-tight text-[var(--foreground)] ${r.price > 0 ? "text-2xl" : "text-lg"}`}>{r.priceText}</div>
                  {r.history.length >= 2 && (
                    <svg viewBox="0 0 100 32" width="100" height="32" role="img" aria-label="Recent price history">
                      <polyline points={sparkPoints(r.history, 100, 32)} fill="none" stroke={TONE_STROKE[r.tone]} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                </div>
                {r.isLow && <span className="pd-chip pd-chip--down self-start">Lowest in 90 days</span>}
              </Link>
            ))}
          </section>
        );
      })}
    </div>
  );
}
