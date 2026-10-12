"use client";

import React from "react";
import Link from "next/link";
import { CatalogRow, Tone, TONE_CLASSES, TONE_STROKE, changeLabel, sparkPoints } from "./useCatalogRows";

const LANES: { tone: Tone; title: string; help: string; dot: string }[] = [
  { tone: "down", title: "Cheaper now", help: "Lower than when it was first recorded", dot: "bg-emerald-500" },
  { tone: "flat", title: "Holding steady", help: "No change in the recent history", dot: "bg-indigo-500" },
  { tone: "up", title: "Pricier now", help: "Higher than when it was first recorded", dot: "bg-rose-500" },
];

/** Lanes: every tracked product sorted by what its price has done, so the answer to "what got cheaper?" is the first column. */
export function CatalogLanes({ rows }: { rows: CatalogRow[] }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start" aria-label="Tracked products by price movement">
      {LANES.map((lane) => {
        const items = rows.filter((r) => r.tone === lane.tone);
        return (
          <section key={lane.tone} className="rounded-3xl p-4 border border-[var(--border)] bg-[var(--surface)] flex flex-col gap-3 min-w-0">
            <header className="flex items-center gap-2.5">
              <span className={`w-3 h-3 rounded-full ${lane.dot}`} aria-hidden="true" />
              <h3 className="text-base font-bold text-[var(--foreground)]">{lane.title}</h3>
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
                  <div className="text-2xl font-black tabular-nums tracking-tight text-[var(--foreground)]">{r.priceText}</div>
                  {r.history.length >= 2 && (
                    <svg viewBox="0 0 100 32" width="100" height="32" role="img" aria-label="Recent price history">
                      <polyline points={sparkPoints(r.history, 100, 32)} fill="none" stroke={TONE_STROKE[r.tone]} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                </div>
                {r.isLow && <span className="text-[11px] font-bold text-amber-600 dark:text-amber-300">90-day low</span>}
              </Link>
            ))}
          </section>
        );
      })}
    </div>
  );
}
