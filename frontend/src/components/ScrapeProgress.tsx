"use client";

import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Loader2 } from "lucide-react";

interface ScrapeProgressProps {
  /** Latest real step reported by the server. Each distinct label is added to the timeline when it arrives. */
  stage: string;
  /** True once the product has been read and saved. */
  finished?: boolean;
}

type Step = { label: string; at: number };

/**
 * Live view of one scrape: a timeline of the steps the server really reported (nothing is pre-filled), each with the second it started at.
 * There is no percentage because the number of steps is not known in advance.
 */
export const ScrapeProgress: React.FC<ScrapeProgressProps> = ({ stage, finished = false }) => {
  const [startedAt] = useState(() => Date.now());
  const [steps, setSteps] = useState<Step[]>([]);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!stage) return;
    setSteps((prev) => (prev[prev.length - 1]?.label === stage ? prev : [...prev, { label: stage, at: Math.floor((Date.now() - startedAt) / 1000) }]));
  }, [stage, startedAt]);

  useEffect(() => {
    if (finished) return;
    const id = setInterval(() => setSeconds(Math.floor((Date.now() - startedAt) / 1000)), 250);
    return () => clearInterval(id);
  }, [finished, startedAt]);

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5" role="status" aria-live="polite">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${finished ? "bg-emerald-500 text-black" : "bg-accent/15 text-accent"}`}>
            {finished ? <Check className="h-5 w-5 stroke-[3]" /> : <Loader2 className="h-5 w-5 animate-spin" />}
          </span>
          <div className="min-w-0">
            <p className="text-sm font-bold text-white leading-tight">{finished ? "Saved to your catalog" : "Reading the store page"}</p>
            <p className="text-xs text-zinc-400 mt-0.5">{finished ? "The product is tracked now." : "Some stores take up to a minute."}</p>
          </div>
        </div>
        <span className="shrink-0 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-mono text-zinc-300">
          {finished ? `${steps[steps.length - 1]?.at ?? seconds}s` : `${seconds}s`}
        </span>
      </div>

      {steps.length > 0 && (
        <ol className="mt-4 space-y-0">
          <AnimatePresence initial={false}>
            {steps.map((step, i) => {
              const isCurrent = !finished && i === steps.length - 1;
              const isLast = i === steps.length - 1;
              return (
                <motion.li
                  key={`${i}-${step.label}`}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2 }}
                  className="relative flex gap-3 pb-3 last:pb-0"
                >
                  {!isLast && <span className="absolute left-[9px] top-5 h-[calc(100%-12px)] w-px bg-white/10" aria-hidden="true" />}
                  <span className={`relative mt-0.5 flex h-[19px] w-[19px] shrink-0 items-center justify-center rounded-full ${isCurrent ? "border border-accent bg-accent/15" : "bg-emerald-500"}`}>
                    {isCurrent ? <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" /> : <Check className="h-3 w-3 stroke-[3.5] text-black" />}
                  </span>
                  <span className="flex min-w-0 flex-1 items-baseline justify-between gap-3">
                    <span className={`text-xs leading-5 ${isCurrent ? "font-semibold text-white" : "text-zinc-400"}`}>{step.label}</span>
                    <span className="shrink-0 text-[11px] font-mono text-zinc-500">{step.at}s</span>
                  </span>
                </motion.li>
              );
            })}
          </AnimatePresence>
        </ol>
      )}
    </div>
  );
};
