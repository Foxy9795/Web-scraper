"use client";

import React, { useEffect, useMemo, useRef } from "react";
import { ExternalLink, Package, X } from "lucide-react";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { getOptimizedImageUrl } from "@/lib/api";
import { KIND_LABEL, REGION_LABEL, SearchItem } from "@/lib/search";

const isOut = (it: SearchItem): boolean => it.stock === "out_of_stock" || it.in_stock === false;
const stockText = (it: SearchItem): string => (isOut(it) ? "Out of stock" : it.stock === "in_stock" || it.in_stock === true ? "In stock" : "Not stated by the store's search");

const money = (price: number | null | undefined, currency?: string | null): string => {
  if (price == null || !Number.isFinite(price)) return "Price not shown";
  const code = (currency || "").toUpperCase();
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: code || "USD", currencyDisplay: "code", maximumFractionDigits: price >= 1000 ? 0 : 2 }).format(price);
  } catch {
    return `${code} ${price}`.trim();
  }
};

const safeHref = (u: string): string => (/^https?:\/\//i.test(u) ? u : "#");

interface Props {
  items: SearchItem[];
  currency: string;
  convertPrice: (amount?: number | null, from?: string, to?: string) => number | null;
  /** true when the server says all of these are the same product in different stores, false when it says they are not, null when it was not asked; \"cheapest\" is claimed only for true; otherwise "cheapest" only compares prices */
  sameProduct: boolean | null;
  onClose: () => void;
}

/** Side-by-side view of 2 to 4 search results. Prices are the stores' search prices (unchecked); the cheapest one that can be bought now is marked. */
export function SearchCompare({ items, currency, convertPrice, sameProduct, onClose }: Props) {
  const box = useRef<HTMLDivElement | null>(null);
  useFocusTrap(box, true);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const converted = useMemo(
    () => items.map((it) => (it.price == null || isOut(it) ? null : convertPrice(it.price, it.currency || "USD", currency))),
    [items, convertPrice, currency],
  );
  const cheapest = useMemo(() => {
    let best = -1;
    converted.forEach((p, i) => {
      if (p !== null && (best < 0 || p < (converted[best] as number))) best = i;
    });
    return best;
  }, [converted]);

  const rows: { label: string; cell: (it: SearchItem, i: number) => React.ReactNode; text: (it: SearchItem, i: number) => string }[] = [
    {
      label: "Price",
      text: (it, i) => String(converted[i] ?? (isOut(it) ? "out" : "none")),
      cell: (it, i) =>
        isOut(it) ? (
          <span className="font-bold text-amber-300">Out of stock</span>
        ) : (
          <span className="font-bold text-white tabular-nums">
            {money(it.price, it.currency)}
            {converted[i] !== null && it.currency && it.currency.toUpperCase() !== currency.toUpperCase() && <span className="block text-xs font-normal text-zinc-300">about {money(converted[i], currency)}</span>}
            {i === cheapest && !notComparable && <span className="mt-1 block w-fit rounded-full bg-emerald-500 px-2 py-0.5 text-[11px] font-semibold text-black">{sameProduct === true ? "Cheapest you can buy" : "Lowest price of these"}</span>}
          </span>
        ),
    },
    { label: "Stock", text: stockText, cell: (it) => stockText(it) },
    { label: "Store", text: (it) => it.store_domain, cell: (it) => it.store_name },
    { label: "Where", text: (it) => it.store_region, cell: (it) => `${REGION_LABEL[it.store_region] ?? it.store_region}${it.store_country ? ` · ${it.store_country}` : ""}` },
    { label: "Name", text: (it) => it.title.toLowerCase(), cell: (it) => it.title },
  ];

  const kinds = Array.from(new Set(items.map((i) => i.category).filter((c): c is string => !!c)));
  const notComparable = kinds.length >= 2;       // the titles name different kinds of product: a price comparison would mean nothing
  const kindText = kinds.map((k) => KIND_LABEL[k] ?? k).join(" and ");

  return (
    <div className="ph-fade-in fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" onClick={onClose}>
      <div ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Compare results" onClick={(e) => e.stopPropagation()} className="ph-pop-in relative w-full max-w-5xl max-h-[90vh] overflow-auto rounded-3xl border border-white/10 bg-[var(--surface,#111114)] p-5 sm:p-6">
        <button type="button" onClick={onClose} aria-label="Close" className="absolute top-4 right-4 p-2 rounded-full text-zinc-300 hover:bg-white/10"><X className="w-5 h-5" /></button>
        <h2 className="text-lg font-bold text-white pr-10">Side by side ({items.length})</h2>
        <p className="mt-1 text-xs text-zinc-300">Prices are what each store&apos;s search showed, not checked prices. Rows that differ are highlighted.</p>
        {notComparable ? <p className="mt-2 rounded-lg border border-amber-500/50 bg-amber-500/15 px-3 py-2 text-sm font-semibold text-white" role="note">These are different kinds of product ({kindText}), so comparing their prices is not meaningful. The table only lists their details.</p> : null}
        {!notComparable && sameProduct === false && <p className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-white" role="note">These do not look like the same product, so the table only compares their prices.</p>}
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[640px] border-separate border-spacing-0 text-sm">
            <thead>
              <tr>
                <th className="w-24 p-2" />
                {items.map((it) => (
                  <th key={it.item_id ?? it.url} className="p-2 align-top text-left font-normal">
                    <span className="flex aspect-square w-full max-w-[160px] items-center justify-center overflow-hidden rounded-xl bg-white p-2">
                      {it.image_url ? (
                        <img src={getOptimizedImageUrl(it.image_url, false, 320)} alt="" loading="eager" className="h-full w-full object-contain" />
                      ) : (
                        <Package className="w-8 h-8 text-zinc-500" aria-hidden="true" />
                      )}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const differs = new Set(items.map((it, i) => r.text(it, i))).size > 1;
                return (
                  <tr key={r.label} className={differs ? "bg-amber-500/10" : ""}>
                    <th scope="row" className="p-2 text-left align-top text-xs font-semibold uppercase tracking-wide text-zinc-300">{r.label}</th>
                    {items.map((it, i) => (
                      <td key={it.item_id ?? it.url} className="p-2 align-top text-white">{r.cell(it, i)}</td>
                    ))}
                  </tr>
                );
              })}
              <tr>
                <th scope="row" className="p-2" />
                {items.map((it) => (
                  <td key={it.item_id ?? it.url} className="p-2 align-top">
                    <a href={safeHref(it.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open store page of ${it.store_name} (opens in a new tab)`} className="inline-flex items-center gap-1.5 rounded-lg border border-white/25 px-3 py-2 text-[13px] text-zinc-200 hover:bg-white/5">
                      Open store page <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
