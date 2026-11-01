"use client";

import { popProps } from "@/lib/originRect";
import React, { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import { Check, ExternalLink, Loader2, Plus, X } from "lucide-react";
import Stars from "@/components/Stars";
import { getOptimizedImageUrl, type NewArrival } from "@/lib/api";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { useFocusTrap } from "@/hooks/useFocusTrap";

type TrackState = { s: "working" | "done" | "untracking" | "error"; id?: number; msg?: string } | undefined;

/** The readings we recorded (oldest first), joined by straight lines, with the price range on the left and the first and last dates underneath. */
function PriceReadings({ points, currency }: { points: [string, number][]; currency?: string }) {
  if (points.length < 2) return null;
  const xs = points.map((p) => Date.parse(p[0]));
  const ys = points.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), lo = Math.min(...ys), hi = Math.max(...ys);
  const W = 340, H = 104, L = 54, R = 10, T = 8, B = 22;
  const sx = (x: number) => L + (x1 > x0 ? ((x - x0) / (x1 - x0)) * (W - L - R) : 0);
  const sy = (y: number) => T + (hi > lo ? (1 - (y - lo) / (hi - lo)) * (H - T - B) : (H - T - B) / 2);
  const money = (n: number) => {
    try {
      return n.toLocaleString(undefined, { style: "currency", currency: currency || "USD", maximumFractionDigits: n >= 100 ? 0 : 2 });
    } catch {
      return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
    }
  };
  const day = (t: number) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const d = points.map((_, i) => `${i === 0 ? "M" : "L"} ${sx(xs[i])} ${sy(ys[i])}`).join(" ");
  const mid = (lo + hi) / 2;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-28 w-full" role="img" aria-label={`Price readings from ${money(ys[0])} to ${money(ys[ys.length - 1])}, ${day(x0)} to ${day(x1)}`}>
      {[hi, mid, lo].map((v, i) => (
        <g key={i}>
          <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke="var(--border)" strokeWidth="1" />
          <text x={L - 6} y={sy(v) + 3} textAnchor="end" fontSize="10" fill="var(--muted, #8b8b96)">{hi > lo || i === 1 ? money(v) : ""}</text>
        </g>
      ))}
      <path d={d} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      {points.map((_, i) => (
        <circle key={i} cx={sx(xs[i])} cy={sy(ys[i])} r={i === points.length - 1 ? 4 : 3} fill="var(--accent)" stroke="var(--surface)" strokeWidth="1.5" />
      ))}
      <text x={L} y={H - 5} fontSize="10" textAnchor="start" fill="var(--muted, #8b8b96)">{day(x0)}</text>
      <text x={W - R} y={H - 5} fontSize="10" textAnchor="end" fill="var(--muted, #8b8b96)">{day(x1)}</text>
    </svg>
  );
}

export function ArrivalDialog({
  item, title, priceText, approxText, publishedText, state, onTrack, onClose,
}: {
  item: NewArrival;
  title: string;
  priceText: string;
  approxText: string | null;
  publishedText: string;
  state: TrackState;
  onTrack: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useFocusTrap(ref, true);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  const discount = item.discount_percent && item.discount_percent >= 1 ? item.discount_percent : null;
  const drop = !discount && item.price_drop_percent && item.price_drop_percent >= 1 ? item.price_drop_percent : null;
  const tracked = state?.s === "done";
  return (
    <motion.div
      className="fixed inset-0 z-[90] flex items-end justify-center bg-black/60 p-0 sm:items-center sm:p-6"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0, transition: { duration: 0.22, ease: [0.32, 0.72, 0, 1] } }}
      onClick={onClose}
    >
      <motion.div
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        initial={popProps().initial}
        animate={popProps().animate}
        exit={popProps().exit}
        transition={{ type: "spring", stiffness: 360, damping: 28, mass: 0.8 }}
        style={{ willChange: "transform, opacity" }}
        className="relative max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-3xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-xl sm:rounded-3xl sm:p-6"
      >
        <button type="button" onClick={onClose} aria-label="Close" className="absolute right-3 top-3 z-10 inline-flex h-10 w-10 items-center justify-center rounded-full bg-[var(--pill-bg)] text-zinc-300 hover:text-white">
          <X className="h-5 w-5" />
        </button>
        <div className="grid gap-5 sm:grid-cols-[minmax(0,260px)_1fr]">
          <div className="relative flex aspect-square items-center justify-center overflow-hidden rounded-2xl bg-white p-3">
            {item.image_url ? <img src={getOptimizedImageUrl(item.image_url, true, 640)} alt={title} className="h-full w-full object-contain" /> : <span className="text-sm text-[#3f3f46]">No picture</span>}
          </div>
          <div className="flex min-w-0 flex-col gap-2.5 pr-8">
            <p className="text-xs font-medium text-zinc-300">{item.store_domain}{item.category_label ? ` · ${item.category_label}` : ""}</p>
            <h2 className="text-lg font-semibold leading-snug text-white">{title}</h2>
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="text-2xl font-extrabold tabular-nums text-white">{priceText}</span>
              {discount ? <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-sm font-bold text-emerald-300">-{discount}%</span> : drop ? <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-sm font-bold text-emerald-300" title="Lower than the first price PriceHound saw">↓{drop}%</span> : <span className="rounded-full bg-white/10 px-2 py-0.5 text-sm font-bold text-zinc-200">New</span>}
              {approxText ? <span className="text-sm text-zinc-300" title="Approximate conversion; the store's own price is the one on the left">{approxText}</span> : null}
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
              <dt className="text-zinc-400">Stock</dt>
              <dd className="text-white">{item.in_stock === false ? "Out of stock" : item.in_stock ? "In stock" : "Not stated"}</dd>
              <dt className="text-zinc-400">Published</dt>
              <dd className="text-white">{publishedText}</dd>
              <dt className="text-zinc-400">Rating</dt>
              <dd className="text-white">
                {item.rating ? (
                  <Stars rating={item.rating} count={item.review_count} />
                ) : (
                  "Not stated by the store"
                )}
              </dd>
            </dl>
            {item.history && item.history.length >= 2 ? (
              <div>
                <p className="mb-1 text-xs text-zinc-400">Prices we recorded (each dot is a reading)</p>
                <PriceReadings points={item.history} currency={item.currency} />
              </div>
            ) : (
              <p className="text-xs text-zinc-400">Only one reading so far. The price chart appears after the next change.</p>
            )}
            {state?.s === "error" && <p className="text-sm text-amber-300" role="alert">{(state.msg ?? "Could not track this product.").slice(0, 300)}</p>}
            <div className="mt-auto grid grid-cols-2 gap-2 pt-2">
              <a href={cleanStoreUrl(item.url) || undefined} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl border border-[var(--border)] bg-[var(--pill-bg)] px-3 text-sm font-semibold text-white hover:border-[var(--border-hover)]">
                Open store <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </a>
              <button
                type="button"
                onClick={onTrack}
                disabled={state?.s === "working" || state?.s === "untracking"}
                className={`inline-flex min-h-11 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-3 text-sm font-semibold disabled:opacity-60 ${tracked ? "bg-emerald-400 text-black" : "bg-accent text-[var(--pill-active-text)]"}`}
              >
                {state?.s === "working" || state?.s === "untracking" ? <Loader2 className="h-4 w-4 animate-spin" /> : tracked ? <Check className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
                {tracked ? "Tracked" : "Track"}
              </button>
            </div>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
