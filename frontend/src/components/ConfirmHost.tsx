"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

/**
 * The app's own confirmation box, used instead of the browser's `window.confirm` (which shows "localhost says" and cannot be styled).
 * `askConfirm()` can be called from any handler; the one <ConfirmHost /> mounted in AppShell shows the box and answers the promise.
 */
interface Request {
  message: string;
  confirmLabel: string;
  cancelLabel: string;
  danger: boolean;
  resolve: (ok: boolean) => void;
}

const EVENT = "pricehound-confirm";

export function askConfirm(message: string, opts: { confirmLabel?: string; cancelLabel?: string; danger?: boolean } = {}): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  return new Promise((resolve) => {
    window.dispatchEvent(
      new CustomEvent<Request>(EVENT, { detail: { message, confirmLabel: opts.confirmLabel ?? "Delete", cancelLabel: opts.cancelLabel ?? "Cancel", danger: opts.danger ?? true, resolve } }),
    );
  });
}

export const ConfirmHost: React.FC = () => {
  const [queue, setQueue] = useState<Request[]>([]);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const current = queue[0];

  useEffect(() => {
    const on = (e: Event) => setQueue((q) => [...q, (e as CustomEvent<Request>).detail]);
    window.addEventListener(EVENT, on);
    return () => window.removeEventListener(EVENT, on);
  }, []);

  const answer = useCallback(
    (ok: boolean) => {
      current?.resolve(ok);
      setQueue((q) => q.slice(1));
    },
    [current],
  );

  useEffect(() => {
    if (!current) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") answer(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, answer]);

  if (!current) return null;
  return (
    <div className="ph-fade-in fixed inset-0 z-[200] flex items-center justify-center p-4 bg-black/70" onClick={() => answer(false)}>
      <div role="alertdialog" aria-modal="true" aria-label={current.message} onClick={(e) => e.stopPropagation()} className="ph-pop-in w-full max-w-sm rounded-2xl border border-white/10 bg-[var(--surface,#111114)] p-5 shadow-2xl">
        <p className="text-sm text-white">{current.message}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button ref={cancelRef} type="button" onClick={() => answer(false)} className="px-4 py-2 rounded-xl border border-white/15 text-sm text-zinc-200 hover:bg-white/5">{current.cancelLabel}</button>
          <button type="button" onClick={() => answer(true)} className={`px-4 py-2 rounded-xl text-sm font-bold ${current.danger ? "bg-rose-500/90 text-white hover:bg-rose-500" : "bg-accent text-[var(--pill-active-text)] hover:brightness-110"}`}>{current.confirmLabel}</button>
        </div>
      </div>
    </div>
  );
};
