"use client";

import React, { useState, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { ProductCard } from "@/components/ProductCard";
import { Dropdown } from "@/components/Dropdown";
import { ProductCardSkeleton } from "@/components/ProductCardSkeleton";
import { DashboardMetricsStrip } from "@/components/DashboardMetricsStrip";
import { ProductItem, fetchProducts, peekCachedProducts } from "@/lib/api";
import { useLiveRefresh } from "@/lib/liveSync";
import {
  Search,
  RefreshCw,
  ShoppingBag,
  ShieldCheck,
  ArrowUpDown,
} from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

const CATEGORIES = ["All", "Footwear", "Electronics", "Audio", "Computers", "Apparel", "Appliances"];

export default function HomeClient() {
  const { currency, currencySymbol } = useCurrency();
  const { themeConfig, animationStyle, cardDensity, playClickSound } = useSettings();
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [products, setProducts] = useState<ProductItem[]>(() => {
    if (typeof window === "undefined") return [];
    const cached = peekCachedProducts(currency, "", "");
    return cached && cached.products && cached.products.length > 0 ? cached.products : [];
  });
  const [sortBy, setSortBy] = useState<"default" | "discount" | "price_asc" | "price_desc" | "stores">("default");
  const [isLoading, setIsLoading] = useState(() => {
    if (typeof window === "undefined") return true;
    const cached = peekCachedProducts(currency, "", "");
    return !(cached && cached.products && cached.products.length > 0);
  });
  // Building all the cards at once is one long block of work (about 100 ms here, several times that on a slower PC): it froze the page in the middle of the
  // "back to the catalog" animation. Only the cards that are on screen (and the ones around a restored scroll position) are built first; the rest are plain
  // spacers of the same height and are filled in four at a time while the browser is idle.
  const COLS = 4;
  const [renderCount, setRenderCount] = useState(() => {
    try {
      const y = typeof window !== "undefined" ? Number(window.sessionStorage.getItem("pricehound_catalog_scroll") || 0) : 0;
      const rows = Math.ceil(((Number.isFinite(y) ? y : 0) + (typeof window !== "undefined" ? window.innerHeight : 900)) / 520);
      return y > 0 ? rows * COLS + COLS : COLS;       // one row when opening the catalog; the rows around the saved scroll position when coming back to it
    } catch {
      return COLS;
    }
  });
  const [cardH, setCardH] = useState(640);
  const gridRef = useRef<HTMLDivElement>(null);

  // Initialize from SWR cache immediately if available to prevent layout shift
  useEffect(() => {
    const cached = peekCachedProducts(
      currency,
      searchQuery || undefined,
      selectedCategory === "All" ? undefined : selectedCategory
    );
    if (cached && cached.products && cached.products.length > 0) {
      setProducts(cached.products);
      setIsLoading(false);
    }
  }, [currency, selectedCategory, searchQuery]);

  const loadData = async (force = false) => {
    if (products.length === 0) {
      setIsLoading(true);
    }
    try {
      const data = await fetchProducts(
        currency,
        searchQuery || undefined,
        selectedCategory === "All" ? undefined : selectedCategory,
        force
      );
      setProducts(data.products || []);
    } catch (err) {
      console.warn("Failed to load products, using fallback", err);
    } finally {
      setIsLoading(false);
    }
  };

  useLiveRefresh(() => void loadData(true));      // the catalog follows every change made anywhere (tracking, removing, sizes, re-reads)

  useEffect(() => {
    loadData();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- loadData is recreated every render and reads products.length; adding it would refetch in a loop. This effect is meant to run only when these inputs change.
  }, [selectedCategory, currency]);

  // Coming back from a product page: put the catalog back where it was before the first paint (the spacers keep the page as tall as it was).
  useLayoutEffect(() => {
    if (isLoading || products.length === 0) return;
    try {
      const saved = window.sessionStorage.getItem("pricehound_catalog_scroll");
      if (saved === null) return;
      window.sessionStorage.removeItem("pricehound_catalog_scroll");
      const y = Number(saved);
      if (Number.isFinite(y) && y > 0) window.scrollTo({ top: y, behavior: "auto" });
    } catch {
      /* storage unavailable: start at the top */
    }
  }, [isLoading, products.length]);

  // measure one real card so the spacers have its height
  useLayoutEffect(() => {
    const first = gridRef.current?.firstElementChild as HTMLElement | null | undefined;
    if (first && first.offsetHeight > 200 && Math.abs(first.offsetHeight - cardH) > 4) setCardH(first.offsetHeight);
  }, [cardH]);

  // fill in the rest while the browser is idle, four cards at a time
  useEffect(() => {
    if (renderCount >= products.length) return undefined;
    const run = () => setRenderCount((c) => Math.min(products.length, c + COLS));
    const w = window as unknown as { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number; cancelIdleCallback?: (id: number) => void };
    if (w.requestIdleCallback) {
      const id = w.requestIdleCallback(run, { timeout: 250 });
      return () => w.cancelIdleCallback?.(id);
    }
    const t = window.setTimeout(run, 60);
    return () => window.clearTimeout(t);
  }, [renderCount, products.length]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    playClickSound();
    loadData(true);
  };

  const sortedProducts = useMemo(() => {
    const list = [...products];
    if (sortBy === "discount") {
      return list.sort((a, b) => (b.discount_percent || 0) - (a.discount_percent || 0));
    } else if (sortBy === "price_asc" || sortBy === "price_desc") {
      // A product with no converted price (its currency has no exchange rate) cannot be ranked: it goes last in either direction, never first as "0".
      const direction = sortBy === "price_asc" ? 1 : -1;
      return list.sort((a, b) => {
        if (!a.best_price && !b.best_price) return 0;
        if (!a.best_price) return 1;
        if (!b.best_price) return -1;
        return direction * (a.best_price - b.best_price);
      });
    } else if (sortBy === "stores") {
      return list.sort((a, b) => (b.store_count || 1) - (a.store_count || 1));
    }
    return list;
  }, [products, sortBy]);

  const openQuickView = (id: number) => {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId: id } }));
    }
  };

  const springTransition =
    animationStyle === "playful"
      ? {
          type: "spring" as const,
          stiffness: themeConfig.springConfig.stiffness,
          damping: themeConfig.springConfig.damping,
          mass: themeConfig.springConfig.mass,
        }
      : animationStyle === "silky"
      ? { duration: 0.25, ease: [0.16, 1, 0.3, 1] as [number, number, number, number] }
      : { duration: 0.08 };

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-6 sm:py-10 selection:bg-accent selection:text-black">
        
        {/* Apple-Style Cohesive Centered Hero Section */}
        <div className="relative mb-8 text-center pt-2">
          
          {/* Ambient Lighting Spotlights */}
          <div
            className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[min(44rem,100%)] h-72 rounded-full pointer-events-none opacity-60 transform-gpu"
            style={{
              background: `radial-gradient(ellipse closest-side at 50% 50%, ${themeConfig.glowColor} 0%, transparent 100%)`,   // fades to nothing exactly at the box edge: `circle ... 70%` ended outside the box and left a hard line across the headline
              willChange: "transform",
            }}
          />

          <div className="relative z-10 max-w-5xl mx-auto flex flex-col items-center">
            {/* Authenticity Cert Badge */}
            <div className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} mb-5 border ${themeConfig.accentBorder} shadow-lg`}>
              <ShieldCheck className="w-4 h-4" />
              <span>Prices as the stores showed them, with the date each was read</span>
            </div>

            {/* Main Headline */}
            <h1 className="text-4xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight text-white leading-tight mb-4">
              <span>Price Comparison, </span>
              <span className="text-zinc-400 font-medium whitespace-nowrap">Re-engineered.</span>
            </h1>

            {/* Subtitle */}
            <p className="text-sm sm:text-base lg:text-lg text-zinc-400 max-w-3xl leading-relaxed mb-8">
              Track the products you follow across stores. Every price is one a store showed when it was checked; nothing is estimated.
            </p>

            {/* Centered Integrated Search Bar */}
            <form onSubmit={handleSearchSubmit} className="relative w-full max-w-3xl mx-auto mb-6">
              <div className="apple-glass rounded-full p-2 pl-6 flex items-center gap-3 border border-white/15 shadow-2xl focus-within:border-white/30 transition-all focus-within:ring-2 focus-within:ring-accent/40">
                <Search className="w-5 h-5 text-zinc-400 flex-shrink-0" />
                <input
                  type="text"
                  placeholder="Search your tracked products"
                  value={searchQuery}
                  aria-label="Search catalog products"
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                  }}
                  className="w-full bg-transparent text-sm sm:text-base text-white placeholder-zinc-500 focus:outline-none font-medium"
                />

                <div className="flex items-center gap-2 pr-1.5">
                  <button
                    type="button"
                    title="Sync and refresh catalog"
                    aria-label="Sync and refresh catalog"
                    onClick={() => {
                      playClickSound();
                      loadData(true);
                    }}
                    className="p-2.5 rounded-full text-zinc-400 hover:text-white transition-colors apple-button"
                  >
                    <RefreshCw className={`w-4 h-4 ${isLoading ? `animate-spin ${themeConfig.accentText}` : ""}`} />
                  </button>

                  <motion.button
                    whileHover={animationStyle === "reduced" ? {} : { scale: 1.04 }}
                    whileTap={animationStyle === "reduced" ? {} : { scale: 0.96 }}
                    transition={springTransition}
                    type="submit"
                    aria-label="Submit search query"
                    className={`apple-button px-6 py-2.5 rounded-full text-xs sm:text-sm font-bold ${themeConfig.buttonPrimary} shadow-lg transition-colors`}
                  >
                    Search
                  </motion.button>
                </div>
              </div>
            </form>

            {/* Fluid Category Filter Pills with Sliding Indicator */}
            <div className="flex items-center justify-center flex-wrap gap-2 pt-1" role="tablist" aria-label="Product categories">
              {CATEGORIES.map((cat) => {
                const isSelected = selectedCategory === cat;
                return (
                  <button
                    key={cat}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    aria-label={`Filter by category ${cat}`}
                    data-active={isSelected ? "true" : "false"}
                    onClick={() => {
                      if (isSelected) return;
                      playClickSound();
                      setSelectedCategory(cat);
                    }}
                    className={`relative apple-button px-4 sm:px-5 py-1.5 rounded-full text-xs sm:text-sm font-medium whitespace-nowrap transition-colors duration-200 select-none overflow-hidden focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      isSelected
                        ? "text-black font-bold shadow-md"
                        : "apple-glass-pill text-zinc-400 hover:text-white"
                    }`}
                  >
                    {isSelected && (
                      <motion.div
                        layoutId="active-category-pill"
                        className="absolute inset-0 rounded-full -z-10"
                        style={{ background: themeConfig.primaryColor }}
                        transition={springTransition}
                      />
                    )}
                    <span className={isSelected ? "text-black font-bold" : ""}>{cat}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Live Intelligence KPI Metrics Strip */}
        <DashboardMetricsStrip products={products} currencySymbol={currencySymbol} />

        {/* Catalog Section Header with Interactive Sort Controls */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6 pb-3 border-b border-white/5 mt-8">
          <div className="flex items-center gap-3">
            <h2 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
              Tracked Catalog
            </h2>
            <span className={`text-xs font-mono font-bold px-3 py-1 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
              {sortedProducts.length} Products
            </span>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 apple-glass px-3 py-1.5 rounded-xl border border-white/10 text-xs">
              <ArrowUpDown className="w-3.5 h-3.5 text-zinc-400" />
              <span className="text-zinc-400 font-medium">Sort by:</span>
              <Dropdown
                value={sortBy}
                ariaLabel="Sort catalog products"
                align="right"
                listClassName="w-52"
                options={[
                  { value: "default", label: "Featured" },
                  { value: "discount", label: "Highest Discount %" },
                  { value: "price_asc", label: "Price: Low to High" },
                  { value: "price_desc", label: "Price: High to Low" },
                  { value: "stores", label: "Most Stores" },
                ]}
                onChange={(v) => {
                  playClickSound();
                  setSortBy(v as typeof sortBy);
                }}
                buttonClassName="inline-flex items-center gap-1.5 font-bold text-white"
              />
            </div>
          </div>
        </div>

        {/* Big Impact Product Showcase Grid with Skeletons */}
        {isLoading ? (
          <div className={cardDensity === "compact" ? "grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-6" : "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6"} aria-live="polite">
            {[...Array(8)].map((_, i) => (
              <ProductCardSkeleton key={i} />
            ))}
          </div>
        ) : sortedProducts.length > 0 ? (
          <div ref={gridRef} className={cardDensity === "compact" ? "grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-6" : "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6"}>
            {sortedProducts.map((prod, i) =>
              i < renderCount ? (
                <ProductCard
                  key={prod.id}
                  product={prod}
                  currencySymbol={currencySymbol}
                  onQuickView={openQuickView}
                />
              ) : (
                <div key={prod.id} aria-hidden="true" style={{ height: cardH }} />
              ),
            )}
          </div>
        ) : (
          <div className="apple-glass rounded-3xl p-12 text-center max-w-md mx-auto my-12 border border-white/5">
            <ShoppingBag className="w-12 h-12 text-zinc-600 mx-auto mb-4" />
            <h3 className="text-base font-bold text-white mb-1">No products found</h3>
            <p className="text-xs text-zinc-400 mb-6 leading-relaxed">
              {searchQuery
                ? `None of your tracked products match "${searchQuery}". To look for it in the stores, use the Search page.`
                : "No products currently tracked in this category."}
            </p>
            {searchQuery && (
              <Link
                href={`/search?q=${encodeURIComponent(searchQuery.trim())}`}
                onClick={() => playClickSound()}
                className={`apple-button inline-flex items-center px-5 py-2 mr-2 rounded-full text-xs font-bold ${themeConfig.buttonPrimary}`}
              >
                Search the stores for &ldquo;{searchQuery.trim()}&rdquo;
              </Link>
            )}
            {searchQuery && (
              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  setSearchQuery("");
                  setSelectedCategory("All");
                  loadData(true);
                }}
                className={`apple-button px-5 py-2 rounded-full text-xs font-bold ${themeConfig.buttonPrimary}`}
              >
                Clear Filters
              </button>
            )}
          </div>
        )}
      </main>
    </IOSPageTransition>
  );
}
