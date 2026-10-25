"use client";

import { useEffect, useState } from "react";
import { fetchStores } from "@/lib/api";

/** How many stores the backend lists (from the store directory API); null until it answers or if it cannot be reached. */
export function useStoreCount(): number | null {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    let cancelled = false;
    fetchStores("ALL", "ALL", "ALL")
      .then((res) => {
        if (cancelled) return;
        const n = res.summary?.total ?? res.total_count;
        if (typeof n === "number" && n > 0) setCount(n);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  return count;
}
