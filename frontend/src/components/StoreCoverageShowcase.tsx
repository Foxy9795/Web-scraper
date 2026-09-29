"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Store, Globe, CheckCircle2, Search, ArrowRight, ShieldCheck } from "lucide-react";

interface StoreItem {
  name: string;
  domain: string;
  category: string;
  region: string;
  tier: 1 | 2;
  popularItems: string;
}

const FEATURED_STORES: StoreItem[] = [
  { name: "Walmart", domain: "walmart.com", category: "Electronics, Home, Grocery", region: "US", tier: 1, popularItems: "Laptops, TVs, Consoles" },
  { name: "Amazon", domain: "amazon.com", category: "Everything & Global Marketplace", region: "Global", tier: 1, popularItems: "Processors, Audio, Wearables" },
  { name: "Newegg", domain: "newegg.com", category: "PC Hardware & Tech", region: "US", tier: 1, popularItems: "CPUs, GPUs, Motherboards" },
  { name: "Best Buy", domain: "bestbuy.com", category: "Consumer Electronics & Appliances", region: "US", tier: 1, popularItems: "Headphones, Tablets, MacBooks" },
  { name: "Target", domain: "target.com", category: "Apparel, Home & Tech", region: "US", tier: 1, popularItems: "Smart Home, Toys, Apparel" },
  { name: "B&H Photo Video", domain: "bhphotovideo.com", category: "Cameras, Pro Audio & Laptops", region: "US", tier: 1, popularItems: "Sony, Canon, Apple Pro" },
  { name: "Nike Official", domain: "nike.com", category: "Footwear & Athletic Apparel", region: "Global", tier: 1, popularItems: "Air Max, Dunks, Jordan" },
  { name: "Micro Center", domain: "microcenter.com", category: "PC Builds & In-Store Deals", region: "US", tier: 1, popularItems: "Processors, RAM, SSDs" },
  { name: "Costco", domain: "costco.com", category: "Wholesale & Member Deals", region: "US", tier: 1, popularItems: "Laptops, TVs, Bundles" },
  { name: "Sephora", domain: "sephora.com", category: "Beauty, Skincare & Fragrance", region: "Global", tier: 1, popularItems: "Perfumes, Dyson Airwrap" },
  { name: "Flipkart", domain: "flipkart.com", category: "India Major Marketplace", region: "IN", tier: 1, popularItems: "Smartphones, Laptops, Audio" },
  { name: "eBay", domain: "ebay.com", category: "Global Auction & Direct Buy", region: "Global", tier: 1, popularItems: "Sneakers, Tech, Collectibles" },
];

export const StoreCoverageShowcase: React.FC = () => {
  const [search, setSearch] = useState("");

  const filteredStores = FEATURED_STORES.filter(
    (s) =>
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      s.category.toLowerCase().includes(search.toLowerCase()) ||
      s.popularItems.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="w-full rounded-3xl bg-[#121215] border border-white/[0.08] p-6 sm:p-8 lg:p-10 my-8 shadow-xl">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8 pb-6 border-b border-white/[0.08]">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 mb-2">
            <Globe className="w-3.5 h-3.5 text-emerald-400" />
            <span>GLOBAL RETAILER COVERAGE</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Track Prices Across 850+ Verified Stores
          </h2>
          <p className="text-sm text-zinc-400 mt-1 max-w-xl">
            We scan 25 major enterprise retailers with dedicated scrapers and 826 specialty D2C stores dynamically so you always see authentic, real-time prices.
          </p>
        </div>

        {/* Store Search */}
        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-zinc-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            placeholder="Search stores (e.g. Walmart, Nike)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-xl bg-black/50 border border-white/[0.1] text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
          />
        </div>
      </div>

      {/* Stores Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {filteredStores.map((store) => (
          <div
            key={store.name}
            className="p-4 rounded-2xl bg-black/40 border border-white/[0.06] hover:border-emerald-500/30 transition-all group"
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-bold text-white group-hover:text-emerald-400 transition-colors">
                {store.name}
              </span>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                Live Sync
              </span>
            </div>
            <div className="text-xs text-zinc-400 mb-2 line-clamp-1">
              {store.category}
            </div>
            <div className="text-[11px] text-zinc-500 flex items-center justify-between pt-2 border-t border-white/[0.04]">
              <span>{store.region}</span>
              <span className="text-zinc-400">{store.popularItems}</span>
            </div>
          </div>
        ))}
      </div>

      {/* Coverage Tier Footer (Compliant with Rule 3) */}
      <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/[0.06] flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs text-zinc-400">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>
            <strong>Tier 1</strong>: 25 Major Custom Retailers • <strong>Tier 2</strong>: 826 Universal Schema.org / D2C Brands • <strong>Tier 3</strong>: Fallback Catalog
          </span>
        </div>
        <Link
          href="/stores"
          className="text-white hover:text-emerald-400 font-semibold flex items-center gap-1 shrink-0 transition-colors"
        >
          <span>Explore All 850 Stores</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>
    </div>
  );
};
