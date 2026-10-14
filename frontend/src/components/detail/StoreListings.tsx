"use client";

import React from "react";
import { ExternalLink, Search } from "lucide-react";
import type { StoreListing } from "@/lib/api";
import type { DetailModel, ListingRow } from "./model";
import { DetailKind, dateTime, money, sourceLabel } from "./format";
import { cleanStoreUrl } from "@/lib/urlUtils";

interface Props {
  kind: DetailKind;
  model: DetailModel;
  isDiscovering: boolean;
  discoveryStatus: string | null;
  discoveryLinks: { store: string; url: string }[];
  onDiscover: () => void;
  onSelect: (l: StoreListing) => void;
}

function Facts({ row, isBest }: { row: ListingRow; isBest: boolean }) {
  const src = sourceLabel(row.listing.data_source);
  return (
    <ul className="flex flex-wrap gap-1.5 mt-2" aria-label={`About the ${row.listing.store_name} price`}>
      {isBest && <li><span className="pd-chip pd-chip--down">Lowest right now</span></li>}
      {row.stock === "out_of_stock" && <li><span className="pd-chip pd-chip--warn">Out of stock</span></li>}
      {row.stock === "in_stock" && <li><span className="pd-chip pd-chip--flat">In stock</span></li>}
      {row.stock === "unknown" && <li><span className="pd-chip pd-chip--flat">Stock not stated</span></li>}
      {row.extra && <li><span className="pd-chip pd-chip--flat">{money({ value: row.extra.amount, currency: row.price!.currency, converted: true })} more ({row.extra.pct.toFixed(0)}%)</span></li>}
      {row.belowListPct ? <li><span className="pd-chip pd-chip--flat">{row.belowListPct}% below its list price</span></li> : null}
      {src.tone === "warn" && <li><span className="pd-chip pd-chip--warn">{src.text}</span></li>}
    </ul>
  );
}

function PriceCell({ row, align = "right" }: { row: ListingRow; align?: "left" | "right" }) {
  if (!row.price) {
    return <span className="text-sm font-semibold pd-muted">No price yet</span>;
  }
  const l = row.listing;
  const nativeDiffers = row.price.converted && l.native_currency && l.native_currency.toUpperCase() !== row.price.currency && l.native_price;
  return (
    <div className={align === "right" ? "text-right" : ""}>
      <div className="text-xl font-black tabular-nums pd-fg">{money(row.price)}</div>
      {row.listPrice && <div className="text-xs pd-muted tabular-nums"><span className="sr-only">List price </span><s>{money(row.listPrice)}</s></div>}
      {nativeDiffers ? (
        <div className="text-xs pd-muted tabular-nums">{l.native_currency} {l.native_price!.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div>
      ) : null}
      {!row.price.converted && <div className="text-xs pd-muted">own currency, no rate</div>}
    </div>
  );
}

function Links({ row, onSelect }: { row: ListingRow; onSelect: (l: StoreListing) => void }) {
  const url = cleanStoreUrl(row.listing.url);
  return (
    <div className="flex flex-wrap gap-2 mt-3">
      {url && (
        <a href={url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="pd-btn-quiet min-h-9" aria-label={`Visit ${row.listing.store_name} (opens in a new tab)`}>
          <span>Visit store</span>
          <ExternalLink className="w-3 h-3" aria-hidden="true" />
        </a>
      )}
      <button type="button" className="pd-btn-quiet min-h-9" onClick={() => onSelect(row.listing)} aria-label={`Details of the ${row.listing.store_name} reading`}>
        Details
      </button>
    </div>
  );
}

function StoreName({ row }: { row: ListingRow }) {
  return (
    <div className="min-w-0">
      <div className="font-bold text-base pd-fg break-words">{row.listing.store_name}</div>
      <div className="text-xs pd-muted break-all">{row.listing.store_domain} · checked {dateTime(row.checkedAt)}</div>
    </div>
  );
}

export function StoreListings({ kind, model, isDiscovering, discoveryStatus, discoveryLinks, onDiscover, onSelect }: Props) {
  const { rows, best } = model;
  const priced = rows.filter((r) => r.price).length;

  const header = (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-4">
      <div>
        <h2 className="text-xl font-extrabold tracking-tight pd-fg">Prices at each store</h2>
        <p className="text-sm pd-muted mt-1">
          {rows.length === 0 ? "No store is linked to this product yet." : `${rows.length} ${rows.length === 1 ? "store" : "stores"} linked, ${priced} with a price.`}
        </p>
      </div>
      <button type="button" className="pd-btn-quiet" onClick={onDiscover} disabled={isDiscovering} aria-label="Search other stores for this product">
        <Search className={`w-4 h-4 ${isDiscovering ? "animate-pulse" : ""}`} aria-hidden="true" />
        <span>{isDiscovering ? "Searching other stores..." : "Find it at other stores"}</span>
      </button>
    </div>
  );

  const status = (
    <>
      <div role="status" aria-live="polite">
        {discoveryStatus && <div className="pd-note mb-4 animate-fadeIn">{discoveryStatus}</div>}
      </div>
      {discoveryLinks.length > 0 && (
        <div className="pd-note mb-4 flex-col">
          <p className="font-bold">These stores did not answer an automatic search</p>
          <p className="pd-muted">Open one in your own browser. With the PriceHound extension on, the product page you open is read and added.</p>
          <div className="flex flex-wrap gap-2 mt-1">
            {discoveryLinks.map((l) => (
              <a key={l.store} href={l.url} target="_blank" rel="noopener noreferrer" className="pd-btn-quiet min-h-9">{l.store}<ExternalLink className="w-3 h-3" aria-hidden="true" /></a>
            ))}
          </div>
        </div>
      )}
    </>
  );

  if (rows.length === 0) {
    return (
      <section aria-label="Prices at each store" className="mb-10">
        {header}
        {status}
        <div className="pd-panel text-center py-10">
          <p className="font-bold pd-fg">No stores yet</p>
          <p className="text-sm pd-muted mt-1">Use &ldquo;Find it at other stores&rdquo; to look for this product elsewhere.</p>
        </div>
      </section>
    );
  }

  if (kind === "receipt") {
    return (
      <section aria-label="Prices at each store" className="mb-10">
        {header}
        {status}
        <div className="pd-slip px-5 sm:px-8 pt-3 pb-6 mt-4 mb-4 max-w-3xl mx-auto">
          <div className="text-center text-xs tracking-[0.3em] font-bold pd-ink-soft">STORE PRICES</div>
          <hr className="pd-rule" />
          <ul>
            {rows.map((r, i) => (
              <li key={r.listing.id}>
                {i > 0 && <hr className="pd-rule" />}
                <div className="flex items-start justify-between gap-4">
                  <StoreName row={r} />
                  <PriceCell row={r} />
                </div>
                <Facts row={r} isBest={r === best} />
                <Links row={r} onSelect={onSelect} />
              </li>
            ))}
          </ul>
          <hr className="pd-rule" />
          <div className="flex justify-between font-bold text-sm"><span>STORES LISTED</span><span className="tabular-nums">{rows.length}</span></div>
          <div className="flex justify-between font-bold text-sm"><span>WITH A PRICE</span><span className="tabular-nums">{priced}</span></div>
        </div>
      </section>
    );
  }

  if (kind === "trail") {
    return (
      <section aria-label="Prices at each store" className="mb-10">
        {header}
        {status}
        <ol className="pd-stops flex flex-col gap-4">
          {rows.map((r) => (
            <li key={r.listing.id} className={`pd-stop ${r === best ? "pd-stop--best" : ""}`}>
              <span className="pd-stop-dot" aria-hidden="true" />
              <div className="pd-panel !p-4 sm:!p-5">
                <div className="flex items-start justify-between gap-4">
                  <StoreName row={r} />
                  <PriceCell row={r} />
                </div>
                <Facts row={r} isBest={r === best} />
                <Links row={r} onSelect={onSelect} />
              </div>
            </li>
          ))}
        </ol>
      </section>
    );
  }

  // Lanes (and the clean themes): in stock / out of stock / no price yet
  const lanes: { id: string; title: string; help: string; items: ListingRow[] }[] = [
    { id: "in", title: "In stock", help: "Cheapest first", items: rows.filter((r) => r.price && r.stock !== "out_of_stock") },
    { id: "out", title: "Out of stock", help: "Last price the store showed", items: rows.filter((r) => r.price && r.stock === "out_of_stock") },
    { id: "none", title: "No price yet", help: "Linked, but no price has been read", items: rows.filter((r) => !r.price) },
  ];
  return (
    <section aria-label="Prices at each store" className="mb-10">
      {header}
      {status}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        {lanes.map((lane) => (
          <div key={lane.id} className="pd-lane" role="group" aria-label={lane.title}>
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-base font-extrabold pd-fg">{lane.title}</h3>
              <span className="text-sm font-bold tabular-nums pd-fg">{lane.items.length}</span>
            </div>
            <p className="text-xs pd-muted -mt-2">{lane.help}</p>
            {lane.items.length === 0 && <p className="text-sm pd-muted py-4 text-center">Nothing here.</p>}
            {lane.items.map((r) => (
              <div key={r.listing.id} className="pd-lane-card">
                <div className="flex items-start justify-between gap-3">
                  <StoreName row={r} />
                  <PriceCell row={r} />
                </div>
                <Facts row={r} isBest={r === best} />
                <Links row={r} onSelect={onSelect} />
              </div>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}
