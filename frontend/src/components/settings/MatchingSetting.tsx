"use client";

import React, { useRef, useState } from "react";
import { Link2, Search } from "lucide-react";
import { PossibleMatch, ProductSummary, fetchPossibleMatches, fetchProducts, mergeProducts } from "@/lib/api";
import { matchHintsEnabled, setMatchHintsEnabled } from "@/lib/matchHints";
import { MatchRow } from "@/components/MatchRow";

interface Pair {
  key: string;
  subject: ProductSummary;
  match: PossibleMatch;
}

/** Runs `fn` over `items`, `size` at a time, reporting progress. */
async function inBatches<T>(items: T[], size: number, fn: (item: T) => Promise<void>, onDone: (done: number) => void, stop: () => boolean) {
  let done = 0;
  for (let i = 0; i < items.length && !stop(); i += size) {
    await Promise.all(items.slice(i, i + size).map(fn));
    done = Math.min(items.length, i + size);
    onDone(done);
  }
}

/** Product matching: the switch for the one-time suggestion on product pages, and an on-demand search of everything you track for products that may be the same item. */
export function MatchingSetting() {
  const [on, setOn] = useState<boolean>(() => (typeof window === "undefined" ? true : matchHintsEnabled()));
  const toggle = () => {
    setMatchHintsEnabled(!on);
    setOn(!on);
  };

  const [scanning, setScanning] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [pairs, setPairs] = useState<Pair[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const cancelled = useRef(false);
  // a pair whose titles differ in a model number or size is another product, not a duplicate: it is counted, never offered for combining
  const sameItem = pairs ? pairs.filter((p) => !p.match.difference) : null;
  const differentModels = pairs ? pairs.length - (sameItem?.length ?? 0) : 0;

  const scan = async () => {
    setScanning(true);
    setError(null);
    setNote(null);
    setPairs(null);
    cancelled.current = false;
    try {
      const { products } = await fetchProducts("USD", "", "", true);
      const found = new Map<string, Pair>();
      setProgress({ done: 0, total: products.length });
      await inBatches(
        products,
        4,
        async (p) => {
          try {
            for (const m of await fetchPossibleMatches(p.id)) {
              const key = [p.id, m.id].sort((a, b) => a - b).join("-");
              if (!found.has(key)) found.set(key, { key, subject: p, match: m });
            }
          } catch {
            /* one product that cannot be checked does not stop the scan */
          }
        },
        (done) => {
          setProgress({ done, total: products.length });
          setPairs(Array.from(found.values()));
        },
        () => cancelled.current,
      );
      setPairs(Array.from(found.values()));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not search your products.");
    } finally {
      setScanning(false);
    }
  };

  const combine = async (pair: Pair) => {
    setBusy(pair.key);
    try {
      // the product with fewer stores goes into the one with more
      const smaller = (pair.subject.store_count ?? 0) <= pair.match.stores.length;
      const res = await mergeProducts(smaller ? pair.subject.id : pair.match.id, smaller ? pair.match.id : pair.subject.id);
      setNote(`Combined: ${res.moved_listings} store listing${res.moved_listings === 1 ? "" : "s"} moved.`);
      setPairs((prev) => (prev ? prev.filter((p) => p.subject.id !== pair.subject.id && p.subject.id !== pair.match.id && p.match.id !== pair.subject.id && p.match.id !== pair.match.id) : prev));
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Could not combine them.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <h3 className="text-base font-bold text-white flex items-center gap-2"><Link2 className="w-4 h-4" /> Product matching</h3>
        <p className="text-xs text-zinc-400 max-w-xl">
          PriceHound never combines products without your yes. A product page can offer a single, quiet suggestion when another tracked product is clearly the same item.
        </p>
        <button
          type="button"
          role="switch"
          aria-checked={on}
          onClick={toggle}
          className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.02] px-4 py-3 text-left hover:bg-white/[0.05]"
        >
          <span className={`relative inline-block w-10 h-6 rounded-full transition-colors ${on ? "bg-emerald-500" : "bg-zinc-400/40"}`}>
            <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white shadow transition-all ${on ? "left-[18px]" : "left-0.5"}`} />
          </span>
          <span>
            <span className="block text-sm font-semibold text-white">Suggest matching products on product pages</span>
            <span className="block text-xs text-zinc-400">{on ? "On: a suggestion can appear once on a product page." : "Off: product pages show no suggestions."}</span>
          </span>
        </button>
      </div>

      <div className="space-y-3 pt-6 border-t border-white/5">
        <h3 className="text-base font-bold text-white flex items-center gap-2"><Search className="w-4 h-4" /> Search for similar products</h3>
        <p className="text-xs text-zinc-400 max-w-xl">
          Looks through everything you track for products that may be the same item listed twice, and shows what differs in their titles so you can decide.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={scanning ? () => { cancelled.current = true; } : () => void scan()}
            className="px-4 py-2 rounded-xl text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110"
          >
            {scanning ? "Stop" : pairs ? "Search again" : "Search for similar products"}
          </button>
          {scanning && progress && (
            <span className="flex items-center gap-2 text-xs text-zinc-400">
              <span className="ph-spin inline-block w-3.5 h-3.5" aria-hidden="true" />
              Checked {progress.done} of {progress.total} products · {sameItem?.length ?? 0} possible match{sameItem?.length === 1 ? "" : "es"}
            </span>
          )}
        </div>
        {error && <p className="text-xs text-rose-400">{error}</p>}
        {note && <p className="text-xs text-zinc-300">{note}</p>}
        {sameItem && sameItem.length === 0 && !scanning && <p className="text-xs text-zinc-400">No duplicates found: none of your tracked products is the same item as another.</p>}
        {differentModels > 0 && !scanning && <p className="text-xs text-zinc-500">{differentModels} other pair{differentModels === 1 ? " looks" : "s look"} alike but {differentModels === 1 ? "is a different model or size" : "are different models or sizes"}, so {differentModels === 1 ? "it is" : "they are"} not offered for combining.</p>}
        {sameItem && sameItem.length > 0 && (
          <ul className="space-y-3 max-w-3xl">
            {sameItem.map((pair) => (
              <MatchRow key={pair.key} subject={pair.subject.title} match={pair.match} busy={busy === pair.key} disabled={busy !== null} onCombine={() => void combine(pair)} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
