"use client";

import { useEffect, useRef } from "react";

/**
 * One shared "something changed" signal, so the catalog, New arrivals, Search, Compare and Settings stay in step with each other: every successful change sent to the
 * server (track, remove, size, alert, setting, re-read) raises it (see `components/LiveSync.tsx`), and a page that shows data re-reads it when it hears the signal, when the
 * tab becomes visible again, and now and then while it is open.
 */
export const CHANGE_EVENT = "ph-change";

export function announceChange(kind = "data"): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(CHANGE_EVENT, { detail: kind }));
  try {
    new BroadcastChannel("pricehound").postMessage(kind);      // other open tabs hear it too
  } catch {
    /* no BroadcastChannel: this tab only */
  }
}

export function useLiveRefresh(refresh: () => void, everyMs = 45_000): void {
  const ref = useRef(refresh);
  useEffect(() => {
    ref.current = refresh;
  });
  useEffect(() => {
    let timer = 0;
    const run = () => {
      if (document.visibilityState === "visible") ref.current();
    };
    const onChange = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(run, 350);      // several changes in a row cause one re-read
    };
    window.addEventListener(CHANGE_EVENT, onChange);
    document.addEventListener("visibilitychange", run);
    let channel: BroadcastChannel | null = null;
    try {
      channel = new BroadcastChannel("pricehound");
      channel.onmessage = onChange;
    } catch {
      channel = null;
    }
    const iv = window.setInterval(run, everyMs);
    return () => {
      window.removeEventListener(CHANGE_EVENT, onChange);
      document.removeEventListener("visibilitychange", run);
      window.clearTimeout(timer);
      window.clearInterval(iv);
      channel?.close();
    };
  }, [everyMs]);
}
