"use client";

import React from "react";
import { ExternalLink } from "lucide-react";
import type { DetailModel } from "./model";
import { DetailKind, dateTime, money, percentText, shortDate, sourceLabel } from "./format";
import { describeHistory, whatIsMissing } from "@/lib/priceEvidence";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { sparkPoints } from "@/components/catalog/useCatalogRows";

interface Props {
  kind: DetailKind;
  model: DetailModel;
  /** Buttons (alert, wishlist, ...) shown under the summary. */
  actions: React.ReactNode;
}

/** What may be said about this price, in plain words. Never a verdict without enough history (root CLAUDE.md, "Evidence rule for verdicts"). */
function useFacts(model: DetailModel) {
  const { best, evidence, change } = model;
  const metrics = best?.listing.deal_metrics;
  const chips: { tone: "down" | "up" | "warn" | "flat" | "accent"; text: string }[] = [];

  // "Lowest on record" style claims: only when the backend says so AND the history is long enough here too.
  if (best && evidence.enough && metrics?.is_all_time_low) chips.push({ tone: "down", text: "Lowest price on record" });
  else if (best && evidence.enough && metrics?.is_lowest_in_90_days) chips.push({ tone: "down", text: "Lowest in 90 days" });
  else if (best && !evidence.enough) chips.push({ tone: "flat", text: "Not enough history to judge this price" });

  if (best?.belowListPct) chips.push({ tone: "flat", text: `${best.belowListPct}% below the store's list price` });

  let changeText: string | null = null;
  if (change !== null && evidence.first && Math.abs(change) >= 0.05) {
    changeText = `${change < 0 ? "Down" : "Up"} ${percentText(change)} since the first reading on ${shortDate(evidence.first)}`;
  } else if (change !== null && evidence.first) {
    changeText = `No change since the first reading on ${shortDate(evidence.first)}`;
  }
  return { chips, changeText };
}

function Stock({ stock }: { stock: "in_stock" | "out_of_stock" | "unknown" }) {
  if (stock === "in_stock") return <span className="pd-chip pd-chip--flat">In stock</span>;
  if (stock === "out_of_stock") return <span className="pd-chip pd-chip--warn">Out of stock</span>;
  return <span className="pd-chip pd-chip--flat">Stock not stated</span>;
}

export function PriceSummary({ kind, model, actions }: Props) {
  const { best, noBestReason, evidence, everythingOutOfStock } = model;
  const { chips, changeText } = useFacts(model);

  // The row to show a price for: the best one, or (when everything is out of stock) the cheapest last price we saw.
  const lastSeen = !best && everythingOutOfStock ? model.rows.find((r) => r.price) ?? null : null;
  const shown = best ?? lastSeen;
  const hasPrice = !!shown?.price;
  const label = best ? "Lowest price right now" : lastSeen ? "Out of stock: last price seen" : "Price";
  const note = whatIsMissing(evidence);
  const source = shown ? sourceLabel(shown.listing.data_source) : null;
  const buyUrl = best ? cleanStoreUrl(best.listing.url) : "";

  const priceBlock = hasPrice ? (
    <>
      <div className="pd-price text-5xl sm:text-6xl" data-testid="best-price">{money(shown!.price!)}</div>
      {shown!.price!.converted && shown!.listing.native_currency && shown!.listing.native_currency.toUpperCase() !== shown!.price!.currency && shown!.listing.native_price ? (
        <div className="mt-2 text-sm pd-muted tabular-nums">
          The store charges {shown!.listing.native_currency} {shown!.listing.native_price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        </div>
      ) : !shown!.price!.converted ? (
        <div className="mt-2 text-sm pd-muted">Shown in the store&apos;s own currency: PriceHound has no exchange rate for {shown!.price!.currency}.</div>
      ) : null}
    </>
  ) : (
    <div>
      <div className="text-3xl sm:text-4xl font-black tracking-tight" data-testid="no-price">No price yet</div>
      <p className="mt-2 text-sm pd-muted max-w-md">{noBestReason}</p>
    </div>
  );

  const facts = (
    <ul className="flex flex-wrap gap-2 mt-4" aria-label="About this price">
      {shown && <li><Stock stock={shown.stock} /></li>}
      {chips.map((c) => (
        <li key={c.text}><span className={`pd-chip pd-chip--${c.tone}`}>{c.text}</span></li>
      ))}
    </ul>
  );

  const lines = (
    <dl className="pd-dl text-sm grid gap-1.5">
      {shown && (
        <div className="flex items-baseline gap-2"><dt>Store</dt><dd className="font-bold text-right">{shown.listing.store_name}</dd></div>
      )}
      {shown?.listPrice && (
        <div className="flex items-baseline gap-2"><dt>Store&apos;s list price</dt><dd className="font-bold tabular-nums text-right">{money(shown.listPrice)}</dd></div>
      )}
      {shown && (
        <div className="flex items-baseline gap-2"><dt>Last checked</dt><dd className="font-bold text-right">{dateTime(shown.checkedAt)}</dd></div>
      )}
      {source && (
        <div className="flex items-baseline gap-2"><dt>Price source</dt><dd className="font-bold text-right">{source.text}</dd></div>
      )}
      <div className="flex items-baseline gap-2"><dt>History</dt><dd className="font-bold text-right">{describeHistory(evidence)}{model.historyFromOtherStore ? ` (at ${model.historyFromOtherStore})` : ""}</dd></div>
      {changeText && (
        <div className="flex items-baseline gap-2"><dt>Movement</dt><dd className="font-bold text-right">{changeText}{model.historyFromOtherStore ? ` (at ${model.historyFromOtherStore})` : ""}</dd></div>
      )}
    </dl>
  );

  const buy = best && buyUrl ? (
    <a href={buyUrl} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="pd-btn" aria-label={`Open this product at ${best.listing.store_name} (opens the store in a new tab)`}>
      <span>Open at {best.listing.store_name}</span>
      <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
    </a>
  ) : null;

  const noteEl = note && hasPrice ? <p className="mt-4 text-sm pd-muted max-w-xl">{note}</p> : null;

  if (kind === "receipt") {
    return (
      <section aria-label="Price summary" className="pd-slip px-6 sm:px-8 pt-3 pb-6 mt-8 mb-4">
        <div className="text-center text-xs tracking-[0.3em] font-bold pd-ink-soft">PRICE SLIP</div>
        <hr className="pd-rule" />
        <div className="text-xs font-bold tracking-widest pd-ink-soft mb-2">{label.toUpperCase()}</div>
        {priceBlock}
        <hr className="pd-rule" />
        {lines}
        {facts}
        {noteEl}
        <hr className="pd-rule" />
        <div className="flex flex-wrap items-center gap-2">{buy}{actions}</div>
      </section>
    );
  }

  if (kind === "trail") {
    const ridge = model.series.length >= 2 ? sparkPoints(model.series, 600, 120, 6) : "";
    return (
      <section aria-label="Price summary" className="pd-sky">
        <div className="p-5 sm:p-7">
          <div className="text-xs font-bold tracking-widest uppercase text-white/80">{label}</div>
          <div className="mt-3 text-white">{priceBlock}</div>
          <div className="mt-3 text-sm text-white/90">{shown ? <>at <strong>{shown.listing.store_name}</strong>, last checked {dateTime(shown.checkedAt)}</> : null}</div>
        </div>
        <div className="relative px-0">
          {ridge ? (
            <svg viewBox="0 0 600 120" preserveAspectRatio="none" width="100%" height="110" role="img" aria-label={`Price trail: ${model.series.length} readings, drawn relative to each other`} className="block">
              <polygon points={`${ridge} 594,120 6,120`} fill="#2C2A63" fillOpacity="0.75" />
              <polyline points={ridge} fill="none" stroke="#FFD9B8" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          ) : (
            <div className="h-6" aria-hidden="true" />
          )}
        </div>
        <div className="p-5 sm:p-7 pt-4" style={{ background: "#1b1b3a" }}>
          {lines}
          {facts}
          {noteEl}
          <div className="mt-5 flex flex-wrap items-center gap-2">{buy}{actions}</div>
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Price summary" className="pd-panel my-4">
      <div className="pd-eyebrow">{label}</div>
      <div className="mt-3">{priceBlock}</div>
      {facts}
      <div className="mt-5 pt-5 border-t border-[var(--border)]">{lines}</div>
      {noteEl}
      <div className="mt-5 flex flex-wrap items-center gap-2">{buy}{actions}</div>
    </section>
  );
}
