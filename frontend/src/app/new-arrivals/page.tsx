"use client";

import React from "react";
import { Sparkles } from "lucide-react";
import { ArbitrageStream } from "@/components/pricehound/ArbitrageStream";

/** Products that stores just published and that you do not track yet. Each price is the store's own price in the store's own currency. */
export default function NewArrivalsPage() {
  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex items-center gap-3 mb-2">
        <Sparkles className="w-6 h-6 text-accent" />
        <h1 className="text-3xl font-bold tracking-tight text-white">New arrivals</h1>
      </div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-6">
        Products that stores published recently and that you are not tracking yet. The price shown first is the store&apos;s own price in the store&apos;s own
        currency; the grey amount after it is an approximate conversion into your display currency. Press + to start tracking one.
      </p>
      <ArbitrageStream />
    </div>
  );
}
