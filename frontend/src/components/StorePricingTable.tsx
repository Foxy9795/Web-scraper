"use client";

import React from "react";
import { StoreListing } from "../lib/api";
import { StoreLogo } from "./StoreLogo";
import { ExternalLink, CheckCircle2, XCircle, Sparkles, ShieldAlert, Cpu } from "lucide-react";

interface StorePricingTableProps {
  prices: StoreListing[];
}

export const StorePricingTable: React.FC<StorePricingTableProps> = ({ prices }) => {
  const getLayerBadge = (layer?: string) => {
    switch (layer) {
      case "layer1_httpx":
        return { label: "Layer 1: HTTPX Direct", color: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20" };
      case "layer2_curl_cffi":
      case "layer2_jsonld":
        return { label: "Layer 2: TLS Impersonation", color: "bg-blue-500/10 text-blue-400 border-blue-500/20" };
      case "layer3_search_resolver":
        return { label: "Layer 3: Search Resolver", color: "bg-amber-500/10 text-amber-400 border-amber-500/20" };
      case "layer4_playwright":
        return { label: "Layer 4: Playwright SPA", color: "bg-pink-500/10 text-pink-400 border-pink-500/20" };
      case "layer5_managed_api":
        return { label: "Layer 5: Managed API", color: "bg-purple-500/10 text-purple-400 border-purple-500/20" };
      case "extension":
        return { label: "Browser Extension Ingest", color: "bg-cyan-500/10 text-cyan-400 border-cyan-500/20" };
      default:
        return { label: layer || "Direct Scrape", color: "bg-zinc-900 text-zinc-400 border-zinc-700" };
    }
  };


  const getConfidenceBadge = (score: number) => {
    const pct = Math.round(score * 100);
    if (pct >= 90) {
      return (
        <span className="text-[11px] font-mono font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 rounded-full">
          {pct}% Match
        </span>
      );
    } else if (pct >= 75) {
      return (
        <span className="text-[11px] font-mono font-bold text-amber-400 bg-amber-500/10 border border-amber-500/20 px-2 py-0.5 rounded-full">
          {pct}% Match
        </span>
      );
    } else {
      return (
        <span className="text-[11px] font-mono font-bold text-rose-400 bg-rose-500/10 border border-rose-500/20 px-2 py-0.5 rounded-full flex items-center gap-1">
          <ShieldAlert className="w-3 h-3" /> {pct}% (Review)
        </span>
      );
    }
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm text-zinc-300">
        <thead className="bg-black/60 text-xs uppercase text-zinc-400 font-semibold border-b border-zinc-800">
          <tr>
            <th className="py-3 px-4">Retailer Store</th>
            <th className="py-3 px-4">Entity Match</th>
            <th className="py-3 px-4">Resolution Layer</th>
            <th className="py-3 px-4">Stock Status</th>
            <th className="py-3 px-4 text-right">Price Matrix</th>
            <th className="py-3 px-4 text-right">Action</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-800/60">
          {prices.map((p, idx) => {
            const badge = getLayerBadge(p.resolution_layer);
            return (
              <tr key={p.id || idx} className="hover:bg-zinc-900/40 transition">
                <td className="py-4 px-4 font-bold text-white">
                  <div className="flex items-center gap-2.5">
                    <StoreLogo domain={p.store_domain} size={28} className="rounded-xl border border-zinc-700" />
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="capitalize">{p.store_domain.replace(".com", "").replace(".in", "")}</span>
                        {idx === 0 && (
                          <span className="text-[11px] font-bold bg-emerald-500 text-black px-1.5 py-0.2 rounded font-sans uppercase">
                            Best Deal
                          </span>
                        )}
                      </div>
                      {p.title && (
                        <div className="text-[11px] text-zinc-500 font-normal line-clamp-1 max-w-xs mt-0.5">
                          {p.title}
                        </div>
                      )}
                    </div>
                  </div>
                </td>


                <td className="py-4 px-4">{getConfidenceBadge(p.confidence_score || 1.0)}</td>

                <td className="py-4 px-4">
                  <span className={`text-[11px] font-mono px-2.5 py-1 rounded-md border font-medium ${badge.color}`}>
                    {badge.label}
                  </span>
                </td>

                <td className="py-4 px-4">
                  {p.in_stock ? (
                    <span className="flex items-center gap-1.5 text-xs text-emerald-400 font-medium">
                      <CheckCircle2 className="w-3.5 h-3.5" /> In Stock
                    </span>
                  ) : (
                    <span className="flex items-center gap-1.5 text-xs text-zinc-500 font-medium">
                      <XCircle className="w-3.5 h-3.5" /> Sold Out
                    </span>
                  )}
                </td>

                <td className="py-4 px-4 text-right">
                  <div className="font-extrabold text-base text-white">
                    {p.converted_formatted || p.formatted_price}
                  </div>
                  {p.converted_formatted && p.converted_formatted !== p.formatted_price && (
                    <div className="text-[11px] text-zinc-500 font-mono">Orig: {p.formatted_price}</div>
                  )}
                  {p.shipping_cost != null && (
                    <div className="text-[11px] text-zinc-400 font-mono">
                      {p.shipping_cost === 0 ? "Free shipping" : `+ ${p.native_currency} ${p.shipping_cost.toFixed(2)} shipping`}
                    </div>
                  )}
                  {p.condition && p.condition !== "new" && (
                    <div className="text-[11px] text-amber-300 font-mono uppercase">{p.condition}</div>
                  )}
                </td>

                <td className="py-4 px-4 text-right">
                  <a
                    href={p.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-zinc-900 hover:bg-emerald-500 hover:text-black text-zinc-200 text-xs font-bold rounded-lg transition"
                  >
                    Store <ExternalLink className="w-3 h-3" />
                  </a>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
