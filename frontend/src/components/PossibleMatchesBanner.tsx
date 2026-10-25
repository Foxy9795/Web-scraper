"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Link2, X } from "lucide-react";
import { PossibleMatch, fetchPossibleMatches, mergeProducts } from "@/lib/api";
import { matchHintsEnabled } from "@/lib/matchHints";
import { MatchRow } from "@/components/MatchRow";

const dismissedKey = (productId: number) => `ph:match-banner-dismissed:${productId}`;
const wasDismissed = (productId: number) => {
  try {
    return localStorage.getItem(dismissedKey(productId)) === "1";
  } catch {
    return false;
  }
};

/**
 * One quiet suggestion on a product page: another tracked product that is, on the evidence, the same item. Only matches PriceHound would itself combine are
 * offered (a different model or size is never suggested here), and once it is closed it does not come back for this product. Looking for other similar
 * products on purpose is done in Settings -> Product matching.
 */
export function PossibleMatchesBanner({ productId, storeCount }: { productId: number; storeCount: number }) {
  const router = useRouter();
  const [matches, setMatches] = useState<PossibleMatch[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [closed, setClosed] = useState(false);

  useEffect(() => {
    if (!matchHintsEnabled() || wasDismissed(productId)) return;
    let cancelled = false;
    fetchPossibleMatches(productId)
      .then((m) => !cancelled && setMatches(m.filter((x) => !x.difference).slice(0, 1)))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [productId]);

  const close = () => {
    try {
      localStorage.setItem(dismissedKey(productId), "1");
    } catch {
      /* the choice then only lasts for this visit */
    }
    setClosed(true);
  };

  const combine = async (m: PossibleMatch) => {
    // The product with fewer stores is merged into the one with more; the page then shows the combined product.
    const thisIsSmaller = storeCount <= m.stores.length;
    const sourceId = thisIsSmaller ? productId : m.id;
    const targetId = thisIsSmaller ? m.id : productId;
    setBusy(m.id);
    try {
      const res = await mergeProducts(sourceId, targetId);
      setMessage(`Combined: ${res.moved_listings} store listing${res.moved_listings === 1 ? "" : "s"} moved.`);
      setMatches((prev) => prev.filter((x) => x.id !== m.id));
      if (targetId !== productId) router.push(`/products/${targetId}`);
      else router.refresh();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not combine them.");
    } finally {
      setBusy(null);
    }
  };

  if (closed || (matches.length === 0 && !message)) return null;
  return (
    <section className="mb-6 rounded-2xl border border-sky-500/25 bg-sky-500/5 p-4 sm:p-5" aria-label="Possibly the same product">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="flex items-center gap-2 text-sm font-semibold text-sky-500"><Link2 className="w-4 h-4" /> Same product, listed separately?</p>
          <p className="text-xs text-zinc-500 mt-0.5">Combine them to compare every store in one place.</p>
        </div>
        <button type="button" onClick={close} aria-label="Close this suggestion" className="p-1.5 -m-1 rounded-full text-zinc-400 hover:text-white hover:bg-white/10 shrink-0">
          <X className="w-4 h-4" />
        </button>
      </div>
      {message && <p className="text-xs text-zinc-300 mt-2">{message}</p>}
      <ul className="mt-3 space-y-2">
        {matches.map((m) => (
          <MatchRow key={m.id} match={m} busy={busy === m.id} disabled={busy !== null} onCombine={() => void combine(m)} />
        ))}
      </ul>
    </section>
  );
}
