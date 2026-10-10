"use client";

import React, { useState } from "react";
import { StoreListing } from "@/lib/api";
import { useCurrency, getCurrencySymbol, ShownAmount } from "@/context/CurrencyContext";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { ExternalLink, CheckCircle2, XCircle, ArrowRightLeft, ShieldCheck, Zap } from "lucide-react";

interface StoreVersusComparatorProps {
  listings: StoreListing[];
  currency: string;
  currencySymbol: string;
}

export const StoreVersusComparator: React.FC<StoreVersusComparatorProps> = ({
  listings,
  currency,
  currencySymbol,
}) => {
  const { convertOrNative } = useCurrency();

  // Filter listings with valid prices
  const validListings = listings.filter((l) => (l.native_price || l.converted_price || 0) > 0);

  const [storeAId, setStoreAId] = useState<number>(validListings[0]?.id || 0);
  const [storeBId, setStoreBId] = useState<number>(validListings[1]?.id || validListings[0]?.id || 0);

  if (validListings.length < 2) return null;

  const listingA = validListings.find((l) => l.id === storeAId) || validListings[0];
  const listingB = validListings.find((l) => l.id === storeBId) || validListings[1];

  // Each price in the display currency when there is an exchange rate, otherwise the store's own price in its own currency.
  const shownFor = (l: StoreListing): ShownAmount => convertOrNative(l.native_price ?? l.converted_price ?? 0, l.native_currency || "USD", currency);
  const symbolOf = (shown: ShownAmount): string => (shown.converted ? currencySymbol : getCurrencySymbol(shown.currency));
  const shownA = shownFor(listingA);
  const shownB = shownFor(listingB);
  const priceA = shownA.value;
  const priceB = shownB.value;

  // A verdict needs both prices in one currency; without an exchange rate they are shown side by side but not ranked.
  const comparable = shownA.currency === shownB.currency;
  const priceDiff = Math.abs(priceA - priceB);
  const isTied = comparable && priceDiff < 0.01;
  const winner = !comparable || isTied ? null : priceA < priceB ? listingA : listingB;

  return (
    <div className="w-full rounded-2xl bg-[#121215] border border-white/[0.08] p-5 shadow-xl my-6">
      <div className="flex items-center justify-between pb-3 mb-4 border-b border-white/[0.06]">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
            <ArrowRightLeft className="w-3.5 h-3.5" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white">Store Versus Comparator</h3>
            <p className="text-[11px] text-zinc-400">Head-to-head live price, in-stock verification & shipping comparison</p>
          </div>
        </div>

        {/* Verdict Badge */}
        <div>
          {!comparable ? (
            <span className="px-2.5 py-1 rounded-full text-xs font-mono font-bold bg-zinc-500/15 text-zinc-300 border border-white/10">
              NO EXCHANGE RATE: PRICES NOT COMPARED
            </span>
          ) : isTied ? (
            <span className="px-2.5 py-1 rounded-full text-xs font-mono font-bold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
              PRICES TIED ({symbolOf(shownA)}{priceA.toFixed(2)})
            </span>
          ) : winner ? (
            <span className="px-2.5 py-1 rounded-full text-xs font-mono font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              {winner.store_name} IS {symbolOf(shownA)}{priceDiff.toFixed(2)} CHEAPER
            </span>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 relative">
        {/* Store A Card */}
        <div className={`p-4 rounded-xl border transition-all ${winner?.id === listingA.id ? "bg-emerald-500/[0.04] border-emerald-500/40" : "bg-black/40 border-white/[0.06]"}`}>
          <div className="flex items-center justify-between mb-3">
            <label className="text-[11px] font-mono text-zinc-400">Retailer A</label>
            <select
              value={storeAId}
              onChange={(e) => setStoreAId(Number(e.target.value))}
              aria-label="Select first store to compare"
              className="px-2.5 py-1 rounded-lg bg-[#18181b] border border-white/10 text-xs font-semibold text-white focus:outline-none focus:border-emerald-500 cursor-pointer"
            >
              {validListings.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.store_name} ({symbolOf(shownFor(l))}{shownFor(l).value.toFixed(2)})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-baseline justify-between mb-2">
            <div>
              <span className="text-2xl font-black font-mono text-white tracking-tight">
                {symbolOf(shownA)}{priceA.toFixed(2)}
              </span>
              {shownA.converted && listingA.native_currency !== currency && (
                <span className="block text-[11px] font-mono text-zinc-400">
                  {listingA.native_currency} {(listingA.native_price ?? 0).toFixed(2)}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              {listingA.in_stock ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  <CheckCircle2 className="w-3 h-3" /> IN STOCK
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-rose-500/10 text-rose-400 border border-rose-500/20">
                  <XCircle className="w-3 h-3" /> OUT OF STOCK
                </span>
              )}
            </div>
          </div>

          <div className="text-[11px] text-zinc-400 font-mono flex items-center justify-between pt-2 border-t border-white/[0.04]">
            <span className="truncate max-w-[180px]">Feed: {listingA.scrape_layer_used ? "Direct Retailer Feed" : "Live Store Feed"}</span>
            <a
              href={cleanStoreUrl(listingA.url)}
              target="_blank"
              rel="noopener noreferrer"
              referrerPolicy="no-referrer"
              className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300 font-medium"
            >
              <span>Visit Store</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>

        {/* Store B Card */}
        <div className={`p-4 rounded-xl border transition-all ${winner?.id === listingB.id ? "bg-emerald-500/[0.04] border-emerald-500/40" : "bg-black/40 border-white/[0.06]"}`}>
          <div className="flex items-center justify-between mb-3">
            <label className="text-[11px] font-mono text-zinc-400">Retailer B</label>
            <select
              value={storeBId}
              onChange={(e) => setStoreBId(Number(e.target.value))}
              aria-label="Select second store to compare"
              className="px-2.5 py-1 rounded-lg bg-[#18181b] border border-white/10 text-xs font-semibold text-white focus:outline-none focus:border-emerald-500 cursor-pointer"
            >
              {validListings.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.store_name} ({symbolOf(shownFor(l))}{shownFor(l).value.toFixed(2)})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-baseline justify-between mb-2">
            <div>
              <span className="text-2xl font-black font-mono text-white tracking-tight">
                {symbolOf(shownB)}{priceB.toFixed(2)}
              </span>
              {shownB.converted && listingB.native_currency !== currency && (
                <span className="block text-[11px] font-mono text-zinc-400">
                  {listingB.native_currency} {(listingB.native_price ?? 0).toFixed(2)}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              {listingB.in_stock ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  <CheckCircle2 className="w-3 h-3" /> IN STOCK
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-rose-500/10 text-rose-400 border border-rose-500/20">
                  <XCircle className="w-3 h-3" /> OUT OF STOCK
                </span>
              )}
            </div>
          </div>

          <div className="text-[11px] text-zinc-400 font-mono flex items-center justify-between pt-2 border-t border-white/[0.04]">
            <span className="truncate max-w-[180px]">Feed: {listingB.scrape_layer_used ? "Direct Retailer Feed" : "Live Store Feed"}</span>
            <a
              href={cleanStoreUrl(listingB.url)}
              target="_blank"
              rel="noopener noreferrer"
              referrerPolicy="no-referrer"
              className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300 font-medium"
            >
              <span>Visit Store</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
};
