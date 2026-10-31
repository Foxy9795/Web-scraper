"use client";

import React, { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Ruler } from "lucide-react";
import { API_BASE, getAuthHeaders, type StoreListing } from "@/lib/api";
import { showAppleToast } from "@/components/AppleToast";

/**
 * "Which size?" for a product whose store page offers sizes (a sneaker, a shirt): the price on such a page belongs to the size that is selected, so a
 * reading made at another size is held and the price of the chosen size is kept. The sizes come from what the store's page showed in the owner's browser.
 */
export function SizePicker({ productId, listings, onChanged }: { productId: number; listings: StoreListing[]; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const { options, pinned, held } = useMemo(() => {
    const seen: string[] = [];
    listings.forEach((l) => (l.size_options ?? []).forEach((o) => !seen.includes(o) && seen.push(o)));
    const pin = listings.map((l) => l.pinned_size).find((p) => !!p) ?? null;
    return { options: seen, pinned: pin, held: listings.some((l) => l.variant_status === "mismatch") };
  }, [listings]);
  if (options.length < 3) return null;

  const choose = async (size: string | null) => {
    setBusy(size ?? "none");
    try {
      const res = await fetch(`${API_BASE}/products/${productId}/variant-pin`, { method: "PATCH", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body: JSON.stringify({ size }) });
      if (!res.ok) throw new Error("not saved");
      showAppleToast({ message: size ? `Tracking size ${size}` : "Size cleared", subtitle: size ? "Readings at another size are ignored" : undefined, type: "success" });
      onChanged();
    } catch {
      showAppleToast({ message: "Could not save the size", type: "error" });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div data-stage className="mb-6 rounded-3xl border border-[var(--border)] bg-[var(--pill-bg)] p-5">
      <div className="mb-3 flex items-center gap-2">
        <Ruler className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
        <h3 className="text-sm font-bold text-[var(--foreground)]">{pinned ? `Tracking size ${pinned}` : "Which size do you want?"}</h3>
      </div>
      <p className="mb-3 text-xs text-zinc-400">
        {pinned
          ? "The price depends on the size. Only readings at this size are counted; a reading at another size is ignored and the last price is kept."
          : "The price on this page depends on the size selected. Pick yours, so a price read at another size is never counted as this product's price."}
        {held ? " A reading at another size was just ignored." : ""}
      </p>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Size">
        {options.map((o) => {
          const on = pinned !== null && o.toLowerCase().replace(/^(us|uk|eu)\s+/, "") === pinned.toLowerCase();
          return (
            <button
              key={o}
              type="button"
              role="radio"
              aria-checked={on}
              disabled={busy !== null}
              onClick={() => void choose(on ? null : o)}
              className={`relative min-h-10 min-w-12 rounded-xl border px-3 text-sm font-semibold transition-colors ${on ? "border-transparent text-[var(--pill-active-text)]" : "border-[var(--border)] text-[var(--foreground)] hover:border-[var(--border-hover)]"}`}
            >
              <AnimatePresence>{on && <motion.span layoutId="size-pill" className="absolute inset-0 rounded-xl bg-[var(--pill-active-bg)]" transition={{ type: "spring", stiffness: 420, damping: 36 }} />}</AnimatePresence>
              <span className="relative">{o}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
