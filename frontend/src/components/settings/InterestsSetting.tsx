"use client";

import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { InterestsPicker } from "@/components/InterestsPicker";
import { showAppleToast } from "@/components/AppleToast";
import { fetchInterests, fetchNewArrivals, saveInterests, type ArrivalCategory } from "@/lib/api";

/** Settings -> What you like: the kinds of products New arrivals shows more of (asked once on the first visit to New arrivals). */
export function InterestsSetting() {
  const [categories, setCategories] = useState<ArrivalCategory[]>([]);
  const [value, setValue] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([fetchNewArrivals(1), fetchInterests()])
      .then(([arrivals, mine]) => {
        if (!live) return;
        setCategories(arrivals.categories ?? []);
        setValue(mine ?? []);
        setSaved(mine ?? []);
      })
      .catch(() => showAppleToast({ message: "Could not load your interests", type: "error" }))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, []);

  const dirty = value.slice().sort().join(",") !== saved.slice().sort().join(",");
  const save = async () => {
    setBusy(true);
    try {
      const next = await saveInterests(value);
      setSaved(next);
      setValue(next);
      showAppleToast({ message: "Saved", subtitle: next.length ? "New arrivals will show more of what you like" : "New arrivals shows the best finds of every kind", type: "success" });
    } catch {
      showAppleToast({ message: "Could not save your interests", type: "error" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold text-white">What you like</h2>
        <p className="mt-1 text-sm text-zinc-300">New arrivals shows more of the kinds of products you pick here, first. Pick none to see the best finds of every kind.</p>
      </div>
      {loading ? (
        <div className="flex items-center gap-2 text-sm text-zinc-300"><Loader2 className="h-4 w-4 animate-spin" /> Loading...</div>
      ) : (
        <>
          <InterestsPicker categories={categories} value={value} onChange={setValue} disabled={busy} />
          <div className="flex justify-end">
            <button type="button" onClick={() => void save()} disabled={!dirty || busy} className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-accent px-5 text-sm font-semibold text-[var(--pill-active-text)] disabled:opacity-50">
              {busy && <Loader2 className="h-4 w-4 animate-spin" />} Save
            </button>
          </div>
        </>
      )}
    </div>
  );
}
