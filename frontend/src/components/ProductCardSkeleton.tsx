"use client";

import React from "react";
import { useSettings } from "@/context/SettingsContext";

export const ProductCardSkeleton: React.FC = () => {
  const { themeConfig, cardDensity } = useSettings();
  const isCompact = cardDensity === "compact";

  return (
    <div
      className="apple-glass rounded-3xl border border-white/10 backdrop-blur-xl p-4 flex flex-col justify-between animate-pulse transition-all"
      style={{ minHeight: isCompact ? "280px" : "360px" }}
    >
      {/* Top badges skeleton */}
      <div className="flex justify-between items-center mb-3">
        <div className="h-5 w-20 bg-white/10 rounded-full" />
        <div className="h-5 w-12 bg-white/10 rounded-full" />
      </div>

      {/* Image Canvas Skeleton */}
      <div className="flex-1 flex items-center justify-center py-6">
        <div className="w-28 h-28 rounded-2xl bg-white/5" />
      </div>

      {/* Product Details Skeleton */}
      <div className="space-y-2 mt-4 pt-3 border-t border-white/5">
        <div className="h-3 w-16 bg-white/10 rounded" />
        <div className="h-4 w-full bg-white/10 rounded" />
        <div className="h-4 w-3/4 bg-white/10 rounded" />
        <div className="flex justify-between items-center pt-2">
          <div className="h-6 w-24 bg-white/15 rounded" />
          <div className="h-4 w-12 bg-white/10 rounded" />
        </div>
      </div>
    </div>
  );
};
