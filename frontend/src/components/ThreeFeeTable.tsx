"use client";

import React from "react";
import { AlertTriangle } from "lucide-react";
import { fmt2 } from "@/lib/format";
import { BASIS_LABEL, LegKey, RouteComponent, RouteRow, StoreRoutes, ThreeFeeResponse } from "@/lib/delivery";

const COLUMNS: { key: LegKey; title: string; hint: string }[] = [
  { key: "store_to_dest", title: "Direct", hint: "The store ships straight to your PIN: its own shipping fee" },
  { key: "store_to_forwarder", title: "Store → forwarder", hint: "The store's domestic shipping to the forwarder's warehouse" },
  { key: "forwarder_fee", title: "Forwarder fee", hint: "The forwarder's own handling / consolidation fee" },
  { key: "intl_leg", title: "International", hint: "Forwarder warehouse to you, at the chargeable weight" },
  { key: "duties", title: "Duties & taxes", hint: "Import duty and tax from the policy table" },
];

const day = (iso?: string | null) => {
  if (!iso) return "";
  const t = Date.parse(iso);
  return Number.isFinite(t) ? new Date(t).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" }) : "";
};

const cur = (n: number, c: string | null) => `${c ?? ""} ${fmt2(n)}`.trim();

/** One fee cell: a figure with its basis and date, or "not stated" with the reason, or "n/a": never an empty cell. */
function Cell({ c, currency }: { c: RouteComponent; currency: string }) {
  if (c.state === "na") {
    return <span className="text-[var(--foreground-muted)] text-xs" title={c.reason ?? "not part of this route"}>n/a</span>;
  }
  if (c.state === "blocked") {
    return (
      <span className="block text-xs text-rose-500 max-w-[11rem] ml-auto">
        does not ship
        <span className="block text-[10px] text-[var(--foreground-muted)] font-normal">{c.reason}</span>
      </span>
    );
  }
  if (c.state === "not_stated") {
    return (
      <span className="block text-xs text-amber-600 max-w-[11rem] ml-auto" title={c.reason ?? ""}>
        not stated
        <span className="block text-[10px] leading-snug text-[var(--foreground-muted)] font-normal">{c.reason}</span>
      </span>
    );
  }
  const partial = c.inputs && (c.inputs as { partial?: boolean }).partial === true;
  const native = c.amount_native !== null && c.currency && c.currency.toUpperCase() !== currency.toUpperCase() ? ` (${cur(c.amount_native, c.currency)})` : "";
  const note = [c.provider, c.basis ? BASIS_LABEL[c.basis] : "", day(c.observed_at)].filter(Boolean).join(" · ");
  return (
    <span className="block" title={`${note}${native}`}>
      <span className="font-mono text-[var(--foreground)]">{c.amount === 0 ? "Free" : `${partial ? "≥ " : ""}${cur(c.amount ?? 0, currency)}`}</span>
      <span className="block text-[10px] leading-snug text-[var(--foreground-muted)] font-normal">
        {c.basis ? BASIS_LABEL[c.basis] : ""}
        {c.observed_at ? ` · ${day(c.observed_at)}` : ""}
        {native}
      </span>
    </span>
  );
}

function Landed({ r, currency }: { r: RouteRow; currency: string }) {
  if (r.complete && r.total !== null) {
    return <span className="font-mono font-bold text-[var(--foreground)]">{cur(r.total, currency)}</span>;
  }
  return (
    <span className="block" title={r.missing.join("\n")}>
      <span className="font-mono font-bold text-[var(--foreground)]">≥ {cur(r.total_known, currency)}</span>
      <span className="block text-[10px] font-normal text-amber-600">incomplete: {r.missing.length} part{r.missing.length === 1 ? "" : "s"} missing</span>
    </span>
  );
}

function VsLocal({ r }: { r: RouteRow }) {
  const v = r.vs_local;
  if (!v) return <span className="text-xs text-[var(--foreground-muted)]">not compared</span>;
  const tone = v.state === "compared" ? ((v.diff ?? 0) > 0 ? "text-rose-500" : "text-emerald-600") : v.known_exceeds_local ? "text-rose-500" : "text-[var(--foreground-muted)]";
  return <span className={`block text-xs max-w-[11rem] ml-auto ${tone}`}>{v.text}</span>;
}

function RouteLine({ st, r, currency }: { st: StoreRoutes; r: RouteRow; currency: string }) {
  const cheapest = st.cheapest_route_id === r.id;
  return (
    <tr className={`border-t border-[var(--border,rgba(255,255,255,0.06))] align-top ${cheapest ? "bg-emerald-500/5" : ""}`}>
      <td className="px-4 py-2.5 text-xs text-[var(--foreground)]">
        <div className="font-medium">
          {r.label}
          {cheapest && <span className="ml-2 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 border border-emerald-500/40">CHEAPEST KNOWN</span>}
          {r.unverified_example && <span className="ml-2 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 border border-amber-500/40" title="This card has no captured date: its prices are placeholders, not a real quote">EXAMPLE RATES, unverified</span>}
          {r.rate_card?.stale && <span className="ml-2 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 border border-amber-500/40">rate card {r.rate_card.age_days} days old</span>}
        </div>
        {r.rate_card && (
          <div className="text-[10px] text-[var(--foreground-muted)]">
            rates {r.rate_card.captured_at ? `captured ${r.rate_card.captured_at}` : "not captured (edit the card)"}
            {r.rate_card.source_url ? <> · <a href={r.rate_card.source_url} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">source</a></> : null}
          </div>
        )}
        {r.days.min !== null && <div className="text-[10px] text-[var(--foreground-muted)]">{r.days.min}{r.days.max && r.days.max !== r.days.min ? `–${r.days.max}` : ""} days (parts that state a time)</div>}
        {r.missing.length > 0 && (
          <details className="mt-1">
            <summary className="cursor-pointer text-[10px] text-amber-600">What is missing ({r.missing.length})</summary>
            <ul className="mt-0.5 list-disc pl-4 text-[10px] text-[var(--foreground-muted)] max-w-[22rem]">
              {r.missing.map((m) => <li key={m}>{m}</li>)}
            </ul>
          </details>
        )}
      </td>
      {COLUMNS.map((col) => (
        <td key={col.key} className="px-3 py-2.5 text-right text-xs"><Cell c={r.components[col.key]} currency={currency} /></td>
      ))}
      <td className="px-3 py-2.5 text-right text-sm"><Landed r={r} currency={currency} /></td>
      <td className="px-4 py-2.5 text-right"><VsLocal r={r} /></td>
    </tr>
  );
}

/**
 * Per store: the three delivery fees (store's direct shipping, store -> forwarder, forwarder fee) plus the international leg and duties, and the landed total, for every route.
 * Every figure says where it came from and when; a part that could not be read says why, and the total then says it is incomplete.
 */
export function ThreeFeeTable({ data }: { data: ThreeFeeResponse }) {
  const currency = data.currency ?? data.summary.currency;
  if (data.stores.length === 0) return <p className="rounded-2xl border border-white/10 px-5 py-6 text-center text-sm text-[var(--foreground-muted)]">No priced listing yet.</p>;
  return (
    <div className="rounded-2xl border border-white/10 overflow-x-auto">
      <table className="w-full text-sm min-w-[64rem]">
        <thead>
          <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-[var(--foreground-muted)]">
            <th className="px-4 py-2.5">Route</th>
            {COLUMNS.map((c) => <th key={c.key} className="px-3 py-2.5 text-right" title={c.hint}>{c.title}</th>)}
            <th className="px-3 py-2.5 text-right" title="Item price plus every part of the route">Landed</th>
            <th className="px-4 py-2.5 text-right" title="Compared with buying in your own country">vs local</th>
          </tr>
        </thead>
        {data.stores.map((st) => (
          <tbody key={st.listing_id}>
            <tr className="border-t border-white/10 bg-white/[0.03]">
              <td colSpan={COLUMNS.length + 3} className="px-4 py-2 text-xs text-[var(--foreground)]">
                <span className="font-semibold">{st.store_name}</span>
                <span className="text-[var(--foreground-muted)]">
                  {st.store_country ? ` · ships from ${st.store_country}` : " · country not known"}
                  {" · item "}{st.price.amount !== null ? cur(st.price.amount, currency) : "price not convertible"}
                  {st.price.amount_native !== null && st.price.currency.toUpperCase() !== currency.toUpperCase() ? ` (${cur(st.price.amount_native, st.price.currency)})` : ""}
                </span>
                {st.in_stock === false && <span className="ml-2 text-amber-600">not available at the moment</span>}
                {st.price_unverified && <span className="ml-2 text-amber-600">price from a search result (unverified)</span>}
                {st.location_used && st.location_used.kind !== "saved_address" && (
                  <span className="ml-2 text-amber-600">
                    {st.location_used.kind === "fallback_probe" ? `read for fallback location ${st.location_used.label} (${st.location_used.country} ${st.location_used.postcode}), not your address` : st.location_used.note}
                  </span>
                )}
                {st.route_diff && <span className="ml-2 text-[var(--foreground-muted)]">· {st.route_diff.text}</span>}
              </td>
            </tr>
            {st.routes.map((r) => <RouteLine key={r.id} st={st} r={r} currency={currency} />)}
          </tbody>
        ))}
      </table>
    </div>
  );
}

export function WeightLine({ data }: { data: ThreeFeeResponse }) {
  const w = data.weight;
  if (w.status === "not_stated" || w.weight_kg === null) {
    return (
      <p className="text-xs text-amber-600 flex items-start gap-1.5">
        <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
        <span>No store page states this product&apos;s weight{w.reason ? ` (${w.reason})` : ""}, so fees that depend on it say &quot;not stated&quot;. Nothing is guessed from the title.</span>
      </p>
    );
  }
  return (
    <p className={`text-xs ${w.status === "conflicting" ? "text-amber-600" : "text-[var(--foreground-muted)]"}`}>
      Parcel weight {w.weight_kg} kg ({w.weight_kind ?? "weight"}, read from {w.source}){w.dims_cm ? `, ${w.dims_cm.join(" × ")} cm` : ""}
      {w.status === "conflicting" ? `. Stores disagree (${w.reason}): the median is used, treat fees that depend on it with care.` : "."}
      {w.updated_at ? ` Read ${day(w.updated_at)}.` : ""}
    </p>
  );
}
