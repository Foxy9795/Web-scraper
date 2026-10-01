"use client";

import React from "react";
import { WideCard } from "./cards/WideCard";
import { TallCard } from "./cards/TallCard";
import { FlashCard, BentoProduct } from "./cards/FlashCard";
import { Reveal } from "./atoms";
import { SearchX } from "lucide-react";

interface BentoCatalogProps {
  products: BentoProduct[];
  onOpenQuickView?: (id: number) => void;
  onTrack?: (id: string | number) => void;
  hideHeader?: boolean;
}

export const BentoCatalog: React.FC<BentoCatalogProps> = ({
  products,
  onOpenQuickView,
  onTrack,
  hideHeader = false,
}) => {
  // Asymmetric tiling generator:
  // Tiles items into groups of 4:
  // Row group 1: WideCard (8 cols) + TallCard (4 cols, 2 rows) / FlashCard (4 cols) + FlashCard (4 cols)
  // Row group 2 (mirrored): TallCard (4 cols, 2 rows) + WideCard (8 cols) / FlashCard (4 cols) + FlashCard (4 cols)
  const fullGroupCount = Math.floor(products.length / 4) * 4;

  const cells = products.map((p, i) => {
    if (i < fullGroupCount) {
      const k = i % 4;
      const isMirrored = Math.floor(i / 4) % 2 === 1;
      if (k === 0) return { product: p, type: isMirrored ? "B" : "A" as const };
      if (k === 1) return { product: p, type: isMirrored ? "A" : "B" as const };
      return { product: p, type: "C" as const };
    }
    const remainder = products.length - fullGroupCount;
    if (remainder === 1) return { product: p, type: "A" as const, fullSpan: true };
    if (remainder === 2) return { product: p, type: i === fullGroupCount ? "A" as const : "C" as const };
    return { product: p, type: "C" as const };
  });

  return (
    <section className={`relative mx-auto max-w-[1440px] ${hideHeader ? "px-0 pb-12 pt-2" : "px-4 sm:px-6 lg:px-8 pb-20 pt-16"}`} data-testid="bento-catalog">
      {/* Section Header */}
      {!hideHeader && (
        <Reveal className="mb-10 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
              The <span className="font-serif font-normal italic text-emerald-300">Catalog</span>
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Real-time price comparisons verified across 850 retailers. Live arbitrage margins update dynamically.
            </p>
          </div>
        </Reveal>
      )}

      {/* Empty State */}
      {cells.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-[32px] border border-dashed border-white/10 py-24 text-center">
          <SearchX className="h-10 w-10 text-slate-500 mb-3" />
          <h3 className="text-lg font-bold text-white">No products found</h3>
          <p className="mt-1 text-xs text-slate-400">
            Try adjusting your search query or filter tags above.
          </p>
        </div>
      ) : (
        /* Asymmetric 12-Column Bento Grid */
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-12 auto-rows-[minmax(320px,auto)]">
          {cells.map(({ product, type, fullSpan }, idx) => {
            const spanClass = fullSpan
              ? "lg:col-span-12"
              : type === "A"
              ? "md:col-span-2 lg:col-span-8"
              : type === "B"
              ? "md:col-span-1 lg:col-span-4 lg:row-span-2"
              : "lg:col-span-4";

            return (
              <div key={`${product.id}-${idx}`} className={spanClass}>
                {type === "A" && (
                  <WideCard
                    product={product}
                    onOpenQuickView={onOpenQuickView}
                    onTrack={onTrack}
                  />
                )}
                {type === "B" && (
                  <TallCard
                    product={product}
                    onOpenQuickView={onOpenQuickView}
                    onTrack={onTrack}
                  />
                )}
                {type === "C" && (
                  <FlashCard
                    product={product}
                    onOpenQuickView={onOpenQuickView}
                    onTrack={onTrack}
                  />
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
