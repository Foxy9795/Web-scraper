"use client";

import React from "react";
import { PossibleMatch } from "@/lib/api";

const Chips = ({ label, words, tone }: { label: string; words: string[]; tone: string }) =>
  words.length === 0 ? null : (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-[11px] text-zinc-500 shrink-0">{label}</span>
      {words.slice(0, 8).map((w) => (
        <span key={w} className={`px-2 py-0.5 rounded-full text-[11px] font-mono border ${tone}`}>{w}</span>
      ))}
    </div>
  );

/**
 * One candidate "same product, listed separately": its title, where it is tracked, what makes the two titles different (as short word chips) and one clear action.
 * Used by the one-time suggestion on a product page and by the similar-products search in Settings.
 */
export function MatchRow({ match, subject, busy, disabled, onCombine }: { match: PossibleMatch; subject?: string; busy: boolean; disabled: boolean; onCombine: () => void }) {
  const here = match.differing_words?.only_here ?? [];
  const there = match.differing_words?.only_there ?? [];
  const identical = here.length === 0 && there.length === 0;
  return (
    <li className="rounded-2xl border border-white/10 bg-white/[0.03] p-4 flex flex-col sm:flex-row sm:items-center gap-4">
      <div className="min-w-0 flex-1 space-y-2">
        {subject && <p className="text-[11px] font-mono uppercase tracking-wider text-zinc-500 truncate" title={subject}>{subject}</p>}
        <p className="text-sm font-semibold text-white leading-snug" title={match.title}>{match.title}</p>
        <p className="text-xs text-zinc-500">
          {match.stores.length > 0 ? `Tracked at ${match.stores.join(", ")}` : "No store yet"}
          {match.same_part_number ? " · same part number" : ` · ${Math.round(match.similarity * 100)}% similar title`}
        </p>
        {identical ? (
          <p className="text-xs text-emerald-600">The titles use the same words.</p>
        ) : (
          <div className="space-y-1.5">
            <Chips label="Only here" words={here} tone="border-white/15 text-zinc-300" />
            <Chips label="Only there" words={there} tone="border-amber-500/40 text-amber-600" />
          </div>
        )}
        {match.shares_stores.length > 0 && <p className="text-[11px] text-zinc-500">Both have a listing at {match.shares_stores.join(", ")}: those stay separate.</p>}
      </div>
      <button
        type="button"
        disabled={disabled}
        onClick={onCombine}
        className="px-4 py-2 rounded-xl text-xs font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110 disabled:opacity-60 disabled:cursor-wait shrink-0 self-start sm:self-center"
      >
        {busy ? "Combining..." : "Combine"}
      </button>
    </li>
  );
}
