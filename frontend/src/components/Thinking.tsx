"use client";

import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";

/** The app's loading sign (see `.ph-loader` in globals.css). Sized by the surrounding font-size; takes its colour from the text colour. */
export function ThinkingGlyph({ className = "" }: { className?: string }) {
  return (
    <span aria-hidden="true" className={`ph-loader-wrap shrink-0 ${className}`}>
      <span className="ph-loader" />
    </span>
  );
}

/**
 * "✻ Combing the shelves... (0:17 · 20 of 850 stores)": a glyph, a word that changes every few seconds and shimmers, and the real counters.
 * `detail` is only ever real numbers handed in by the caller.
 */
export function ThinkingLine({ verbs, detail, className = "" }: { verbs: string[]; detail?: string; className?: string }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => setV((n) => (n + 1) % verbs.length), 3200);
    return () => window.clearInterval(t);
  }, [verbs.length]);
  return (
    <div className={`flex min-w-0 items-center gap-2 text-sm ${className}`} role="status" aria-live="off">
      <ThinkingGlyph className="text-base text-amber-500" />
      <span className="relative inline-block h-5 min-w-0 overflow-hidden">
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={v}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.22 }}
            className="ph-shimmer-text inline-block whitespace-nowrap font-semibold"
          >
            {verbs[v]}…
          </motion.span>
        </AnimatePresence>
      </span>
      {detail ? <span className="min-w-0 truncate text-xs tabular-nums text-zinc-400">({detail})</span> : null}
    </div>
  );
}

/** A number that rolls to its new value (up or down) instead of being swapped. */
export function RollingNumber({ value, className = "" }: { value: number; className?: string }) {
  const [prev, setPrev] = useState(value);
  const [dir, setDir] = useState(1);
  if (prev !== value) {
    setDir(value < prev ? 1 : -1);      // falling numbers leave downward and the new one comes from above
    setPrev(value);
  }
  return (
    <span className={`relative inline-flex h-[1.2em] overflow-hidden align-bottom tabular-nums ${className}`}>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span
          key={value}
          initial={{ y: dir * -0.9 + "em", opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: dir * 0.9 + "em", opacity: 0 }}
          transition={{ type: "spring", stiffness: 420, damping: 34 }}
          className="inline-block"
        >
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}
