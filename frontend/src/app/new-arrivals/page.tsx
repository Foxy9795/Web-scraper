"use client";

import React from "react";
import { Sparkles } from "lucide-react";
import { ArbitrageStream } from "@/components/pricehound/ArbitrageStream";

/** Products that stores just published and that you do not track yet. Each price is the store's own price in the store's own currency. */
export default function NewArrivalsPage() {
  return (
    <div className="w-full max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex items-center gap-3 mb-2">
        <Sparkles className="w-6 h-6 text-accent" />
        <h1 className="text-3xl font-bold tracking-tight text-white">New arrivals</h1>
      </div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-6">The newest products from the stores, in the kinds you chose, shown in your currency.</p>
      <ArbitrageStream />
    </div>
  );
}
