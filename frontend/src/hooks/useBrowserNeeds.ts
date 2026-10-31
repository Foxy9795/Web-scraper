"use client";

import { useEffect, useState } from "react";
import { API_BASE, getAuthHeaders } from "@/lib/api";

/**
 * How many tracked prices still wait for the person's own browser: the server's read failed, or the price only came from a store's search results.
 * The browser extension reads them by itself every couple of hours; this lets the person see that something is still open.
 */
export type BrowserNeed = { listing_id: number; url: string; reason: string; product_id?: number | null; product_title?: string | null; store_name?: string | null };

export function useBrowserNeeds(): { failed: number; unverified: number; rows: BrowserNeed[]; reload: () => void } {
  const [counts, setCounts] = useState<{ failed: number; unverified: number; rows: BrowserNeed[] }>({ failed: 0, unverified: 0, rows: [] });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    const load = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const res = await fetch(`${API_BASE}/extension/due?limit=50`, { headers: getAuthHeaders(), cache: "no-store" });
        if (!res.ok || !live) return;
        const rows: BrowserNeed[] = await res.json();
        setCounts({ failed: rows.filter((r) => r.reason === "server_failed").length, unverified: rows.filter((r) => r.reason === "unverified" || r.reason === "stock_unconfirmed").length, rows: rows.filter((r) => r.reason === "server_failed" || r.reason === "unverified" || r.reason === "stock_unconfirmed") });
      } catch {
        /* the badge is optional: no badge when the list cannot be read */
      }
    };
    void load();
    const t = window.setInterval(load, 20_000);      // short, so the number falls while the extension verifies
    const onVisible = () => void load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      live = false;
      window.clearInterval(t);
    };
  }, [tick]);
  return { ...counts, reload: () => setTick((n) => n + 1) };
}
