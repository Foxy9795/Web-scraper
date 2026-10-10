"use client";

import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Radar } from "lucide-react";

interface ScrapeProgressProps {
  /** Latest real step reported by the server. Each distinct label is added to the list when it arrives. */
  stage: string;
  /** True once the product has been read and saved. */
  finished?: boolean;
}

/**
 * Live view of one scrape. Every row is a step the server really reported (nothing is pre-filled), so the list is
 * as long as the work that actually ran. The bar is a moving shimmer, not a percentage, because the number of
 * steps is not known in advance.
 */
export const ScrapeProgress: React.FC<ScrapeProgressProps> = ({ stage, finished = false }) => {
  const [steps, setSteps] = useState<string[]>([]);
  const [seconds, setSeconds] = useState(0);
  const [startedAt] = useState(() => Date.now());

  useEffect(() => {
    if (!stage) return;
    setSteps((prev) => (prev[prev.length - 1] === stage ? prev : [...prev, stage]));
  }, [stage]);

  useEffect(() => {
    if (finished) return;
    const id = setInterval(() => setSeconds(Math.floor((Date.now() - startedAt) / 1000)), 250);
    return () => clearInterval(id);
  }, [finished, startedAt]);

  return (
    <div className="rounded-xl border border-accent/25 bg-accent/[0.06] p-4 overflow-hidden relative">
      <div className="flex items-center gap-3">
        <div className="relative w-9 h-9 shrink-0 flex items-center justify-center">
          {!finished && (
            <>
              <span className="absolute inset-0 rounded-full border border-accent/40 animate-ping" />
              <span className="absolute inset-1 rounded-full border border-accent/30 animate-pulse" />
            </>
          )}
          <span className="relative w-7 h-7 rounded-full bg-accent/20 border border-accent/50 flex items-center justify-center text-accent">
            {finished ? <Check className="w-4 h-4 stroke-[3]" /> : <Radar className="w-4 h-4 animate-spin [animation-duration:2.4s]" />}
          </span>
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-white leading-tight">{finished ? "Product read and saved" : "Reading the product page"}</p>
          <p className="text-[11px] font-mono text-zinc-400 mt-0.5">{finished ? "Opening your catalog…" : `${seconds}s elapsed · pages can take up to a minute`}</p>
        </div>
      </div>

      <div className="mt-3 h-1 w-full rounded-full bg-white/[0.07] overflow-hidden">
        {finished ? (
          <motion.div className="h-full bg-accent" initial={{ width: "30%" }} animate={{ width: "100%" }} transition={{ duration: 0.4 }} />
        ) : (
          <motion.div
            className="h-full w-2/5 rounded-full bg-gradient-to-r from-transparent via-accent to-transparent"
            animate={{ x: ["-100%", "260%"] }}
            transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
          />
        )}
      </div>

      <ul className="mt-3 space-y-1.5">
        <AnimatePresence initial={false}>
          {steps.map((label, i) => {
            const isCurrent = !finished && i === steps.length - 1;
            return (
              <motion.li
                key={`${i}-${label}`}
                initial={{ opacity: 0, x: -8, height: 0 }}
                animate={{ opacity: 1, x: 0, height: "auto" }}
                transition={{ duration: 0.25 }}
                className="flex items-center gap-2.5 text-xs"
              >
                <span className={`w-4 h-4 rounded-full flex items-center justify-center shrink-0 ${isCurrent ? "bg-accent/20" : "bg-accent"}`}>
                  {isCurrent ? <span className="w-1.5 h-1.5 rounded-full bg-accent animate-pulse" /> : <Check className="w-2.5 h-2.5 text-[var(--pill-active-text)] stroke-[3.5]" />}
                </span>
                <span className={isCurrent ? "text-white font-medium" : "text-zinc-400"}>{label}</span>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ul>
    </div>
  );
};
