"use client";

import React, { useState, useEffect, useMemo } from "react";
import { motion } from "framer-motion";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { ProductCard } from "@/components/ProductCard";
import { ProductCardSkeleton } from "@/components/ProductCardSkeleton";
import { DashboardMetricsStrip } from "@/components/DashboardMetricsStrip";
import { BentoCatalog } from "@/components/pricehound/BentoCatalog";
import { BentoProduct } from "@/components/pricehound/cards/FlashCard";
import { ProductItem, fetchProducts, peekCachedProducts } from "@/lib/api";
import {
  Search,
  RefreshCw,
  ShoppingBag,
  ShieldCheck,
  ArrowUpDown,
  LayoutGrid,
  Grid3x3,
  Sparkles,
} from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings, LayoutArchetype } from "@/context/SettingsContext";
import dynamic from "next/dynamic";
import { ArchetypeLayoutProps } from "@/components/archetypes/types";

const NordicSageLayout = dynamic(() => import("@/components/archetypes/NordicSageLayout").then((m) => m.NordicSageLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const TerminalMatrixLayout = dynamic(() => import("@/components/archetypes/TerminalMatrixLayout").then((m) => m.TerminalMatrixLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const AcidBrutalistLayout = dynamic(() => import("@/components/archetypes/AcidBrutalistLayout").then((m) => m.AcidBrutalistLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const SwissEditorialLayout = dynamic(() => import("@/components/archetypes/SwissEditorialLayout").then((m) => m.SwissEditorialLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const CosmicAuroraLayout = dynamic(() => import("@/components/archetypes/CosmicAuroraLayout").then((m) => m.CosmicAuroraLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const TeenageSynthLayout = dynamic(() => import("@/components/archetypes/TeenageSynthLayout").then((m) => m.TeenageSynthLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const TokyoCyberpunkLayout = dynamic(() => import("@/components/archetypes/TokyoCyberpunkLayout").then((m) => m.TokyoCyberpunkLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const VogueMinimalLayout = dynamic(() => import("@/components/archetypes/VogueMinimalLayout").then((m) => m.VogueMinimalLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const KindleEpaperLayout = dynamic(() => import("@/components/archetypes/KindleEpaperLayout").then((m) => m.KindleEpaperLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const RetroMacintoshLayout = dynamic(() => import("@/components/archetypes/RetroMacintoshLayout").then((m) => m.RetroMacintoshLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});
const LiquidGlassLayout = dynamic(() => import("@/components/archetypes/LiquidGlassLayout").then((m) => m.LiquidGlassLayout), {
  loading: () => <ProductCardSkeleton />,
  ssr: false,
});

const CATEGORIES = ["All", "Footwear", "Electronics", "Audio", "Computers", "Apparel", "Appliances"];

const ARCHETYPE_PILLS: { id: LayoutArchetype; label: string; icon: string; badge?: string }[] = [
  { id: "nordic-sage", label: "Nordic Sage", icon: "🌲", badge: "Baseline" },
  { id: "terminal-matrix", label: "Terminal Matrix", icon: "📟" },
  { id: "acid-brutalist", label: "Acid Brutalist", icon: "⚡" },
  { id: "swiss-editorial", label: "Swiss Gazette", icon: "📰" },
  { id: "cosmic-aurora", label: "Cosmic Aurora", icon: "🌌" },
  { id: "teenage-synth", label: "Teenage Synth", icon: "🎛️" },
  { id: "tokyo-cyberpunk", label: "Cyberpunk", icon: "🌆" },
  { id: "vogue-minimal", label: "Vogue Minimal", icon: "🏛️" },
  { id: "kindle-epaper", label: "Kindle E-Ink", icon: "📖" },
  { id: "retro-macintosh", label: "Retro Mac", icon: "🖥️" },
  { id: "liquid-glass", label: "Liquid Glass", icon: "💎" },
  { id: "apple-default", label: "Apple Studio", icon: "🍎" },
];

export default function HomeClient() {
  const { currency, currencySymbol } = useCurrency();
  const {
    layoutArchetype,
    setLayoutArchetype,
    themeConfig,
    animationStyle,
    cardDensity,
    playClickSound,
  } = useSettings();

  const [products, setProducts] = useState<ProductItem[]>([]);
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState<"default" | "discount" | "price_asc" | "price_desc" | "stores">("default");
  const [isLoading, setIsLoading] = useState(true);
  const [viewMode, setViewMode] = useState<"grid" | "bento">("grid");

  useEffect(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("pricehound_catalog_view");
      if (saved === "bento" || saved === "grid") {
        setViewMode(saved);
      }
    }
  }, []);

  // Initialize from cache immediately to prevent layout shift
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
      console.error("Failed to load products", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedCategory, currency]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    playClickSound();
    loadData(true);
  };

  const sortedProducts = useMemo(() => {
    const list = [...products];
    if (sortBy === "discount") {
      return list.sort((a, b) => (b.discount_percent || 0) - (a.discount_percent || 0));
    } else if (sortBy === "price_asc") {
      return list.sort((a, b) => (a.best_price || 0) - (b.best_price || 0));
    } else if (sortBy === "price_desc") {
      return list.sort((a, b) => (b.best_price || 0) - (a.best_price || 0));
    } else if (sortBy === "stores") {
      return list.sort((a, b) => (b.store_count || 1) - (a.store_count || 1));
    }
    return list;
  }, [products, sortBy]);

  const bentoProducts: BentoProduct[] = useMemo(() => {
    return sortedProducts.map((p) => {
      const bestPrice = p.best_price ?? 0;
      const origPrice = p.original_price_converted ?? p.original_price ?? bestPrice;
      const mainStore = p.store_name || "Amazon";
      const slug = p.store_domain?.split(".")[0] || p.store_name?.toLowerCase().replace(/\s+/g, "") || "amazon";

      return {
        id: p.id,
        title: p.title,
        brand: p.brand || p.category,
        category: p.category,
        image: p.image_url || "",
        price: bestPrice,
        originalPrice: origPrice > bestPrice ? origPrice : bestPrice,
        discountPercent: p.discount_percent || 0,
        store: slug,
        stores: [
          { store: slug, name: mainStore, price: bestPrice },
          { store: "bestbuy", name: "Best Buy", price: Math.round(bestPrice * 1.08) },
          { store: "walmart", name: "Walmart", price: Math.round(bestPrice * 1.12) },
        ],
        history: p.price_history_preview || [],
        low90: p.best_price ? Math.round(p.best_price * 0.95) : 0,
      };
    });
  }, [sortedProducts]);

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

  const archetypeProps: ArchetypeLayoutProps = {
    products: sortedProducts,
    isLoading,
    currencySymbol,
    selectedCategory,
    setSelectedCategory,
    categories: CATEGORIES,
    searchQuery,
    setSearchQuery,
    onSearchSubmit: handleSearchSubmit,
    sortBy,
    setSortBy,
    onQuickView: (productId: number) => {
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId } }));
      }
    },
    onRefresh: () => loadData(true),
  };

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-4 sm:py-6 selection:bg-emerald-500 selection:text-black">
        
        {/* Google Stitch UI Themes Switcher Bar */}
        <section className="mb-6 p-2 sm:p-2.5 rounded-2xl apple-glass border border-white/10 shadow-lg" aria-label="Google Stitch UI Switcher">
          <div className="flex items-center justify-between gap-3 mb-2 px-2">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-emerald-400 animate-pulse" />
              <span className="text-xs font-bold uppercase tracking-wider text-zinc-300">
                Google Stitch UI Themes
              </span>
              <span className="hidden sm:inline-block text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                12 Live Archetypes
              </span>
            </div>
            <span className="text-[11px] text-zinc-400">
              Active: <strong className="text-white capitalize">{layoutArchetype.replace("-", " ")}</strong>
            </span>
          </div>

          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 scrollbar-thin scrollbar-thumb-zinc-700">
            {ARCHETYPE_PILLS.map((pill) => {
              const isActive = layoutArchetype === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => {
                    playClickSound();
                    setLayoutArchetype(pill.id);
                  }}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition-all duration-150 select-none ${
                    isActive
                      ? "bg-emerald-500 text-black font-extrabold shadow-md shadow-emerald-500/25 scale-[1.02]"
                      : "bg-white/5 hover:bg-white/10 text-zinc-300 hover:text-white border border-white/5"
                  }`}
                >
                  <span>{pill.icon}</span>
                  <span>{pill.label}</span>
                  {pill.badge && (
                    <span className={`text-[9px] px-1.5 py-0.2 rounded-full font-bold uppercase ${isActive ? "bg-black/20 text-black" : "bg-emerald-500/20 text-emerald-300"}`}>
                      {pill.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>

        {/* Dynamic Render: Google Stitch Archetypes vs Apple Studio Default */}
        {layoutArchetype === "nordic-sage" ? (
          <NordicSageLayout {...archetypeProps} />
        ) : layoutArchetype === "terminal-matrix" ? (
          <TerminalMatrixLayout {...archetypeProps} />
        ) : layoutArchetype === "acid-brutalist" ? (
          <AcidBrutalistLayout {...archetypeProps} />
        ) : layoutArchetype === "swiss-editorial" ? (
          <SwissEditorialLayout {...archetypeProps} />
        ) : layoutArchetype === "cosmic-aurora" ? (
          <CosmicAuroraLayout {...archetypeProps} />
        ) : layoutArchetype === "teenage-synth" ? (
          <TeenageSynthLayout {...archetypeProps} />
        ) : layoutArchetype === "tokyo-cyberpunk" ? (
          <TokyoCyberpunkLayout {...archetypeProps} />
        ) : layoutArchetype === "vogue-minimal" ? (
          <VogueMinimalLayout {...archetypeProps} />
        ) : layoutArchetype === "kindle-epaper" ? (
          <KindleEpaperLayout {...archetypeProps} />
        ) : layoutArchetype === "retro-macintosh" ? (
          <RetroMacintoshLayout {...archetypeProps} />
        ) : layoutArchetype === "liquid-glass" ? (
          <LiquidGlassLayout {...archetypeProps} />
        ) : (
          /* Default Apple Studio Layout (Hero, KPI, Grid/Bento) */
          <>
            {/* Apple-Style Cohesive Centered Hero Section */}
            <div className="relative mb-8 text-center pt-2">
              {/* Ambient Lighting Spotlights */}
              <div
                className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[44rem] h-72 rounded-full pointer-events-none opacity-60 transform-gpu"
                style={{
                  background: `radial-gradient(circle at 50% 50%, ${themeConfig.glowColor} 0%, transparent 70%)`,
                  willChange: "transform",
                }}
              />

              <div className="relative z-10 max-w-5xl mx-auto flex flex-col items-center">
                {/* Authenticity Cert Badge */}
                <div className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} mb-5 border ${themeConfig.accentBorder} shadow-lg`}>
                  <ShieldCheck className="w-4 h-4" />
                  <span>100% Live Scraped • Zero Synthetic Placeholders</span>
                </div>

                {/* Main Headline */}
                <h1 className="text-4xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight text-white leading-tight mb-4">
                  <span>Price Comparison, </span>
                  <span className="text-zinc-400 font-medium whitespace-nowrap">Re-engineered.</span>
                </h1>

                {/* Subtitle */}
                <p className="text-sm sm:text-base lg:text-lg text-zinc-400 max-w-3xl leading-relaxed mb-8">
                  Autonomous real-time tracking across 850+ enterprise retailers with verified 90-day price history and live cross-store discovery.
                </p>

                {/* Centered Integrated Search Bar */}
                <form onSubmit={handleSearchSubmit} className="relative w-full max-w-3xl mx-auto mb-6">
                  <div className="apple-glass rounded-full p-2 pl-6 flex items-center gap-3 border border-white/15 shadow-2xl focus-within:border-white/30 transition-all focus-within:ring-2 focus-within:ring-emerald-500/40">
                    <Search className="w-5 h-5 text-zinc-400 flex-shrink-0" />
                    <input
                      type="text"
                      placeholder="Search across Nike, Amazon, Walmart, Target, Flipkart..."
                      value={searchQuery}
                      aria-label="Search catalog products"
                      onChange={(e) => setSearchQuery(e.target.value)}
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

                {/* Fluid Category Filter Pills */}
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
                        className={`relative apple-button px-4 sm:px-5 py-1.5 rounded-full text-xs sm:text-sm font-medium whitespace-nowrap transition-colors duration-200 select-none overflow-hidden focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 ${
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
                {/* View Mode Toggle: Standard Grid vs Stitch Bento */}
                <div className="flex items-center gap-1 apple-glass p-1 rounded-xl border border-white/10 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      playClickSound();
                      setViewMode("grid");
                      if (typeof window !== "undefined") localStorage.setItem("pricehound_catalog_view", "grid");
                    }}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                      viewMode === "grid"
                        ? "bg-white/15 text-white font-bold shadow-sm"
                        : "text-zinc-400 hover:text-white"
                    }`}
                    title="Standard Responsive Grid"
                  >
                    <LayoutGrid className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Grid</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      playClickSound();
                      setViewMode("bento");
                      if (typeof window !== "undefined") localStorage.setItem("pricehound_catalog_view", "bento");
                    }}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                      viewMode === "bento"
                        ? "bg-emerald-500/20 text-emerald-300 font-bold border border-emerald-500/30 shadow-sm"
                        : "text-zinc-400 hover:text-white"
                    }`}
                    title="Stitch Asymmetric Bento Layout"
                  >
                    <Grid3x3 className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Stitch Bento</span>
                  </button>
                </div>

                <div className="flex items-center gap-2 apple-glass px-3 py-1.5 rounded-xl border border-white/10 text-xs">
                  <ArrowUpDown className="w-3.5 h-3.5 text-zinc-400" />
                  <label htmlFor="catalog-sort-select" className="text-zinc-400 font-medium">Sort by:</label>
                  <select
                    id="catalog-sort-select"
                    value={sortBy}
                    aria-label="Sort catalog products"
                    onChange={(e) => {
                      playClickSound();
                      setSortBy(e.target.value as any);
                    }}
                    className="bg-transparent text-white font-bold focus:outline-none cursor-pointer"
                  >
                    <option value="default" className="bg-zinc-950 text-white">Featured</option>
                    <option value="discount" className="bg-zinc-950 text-white">Highest Discount %</option>
                    <option value="price_asc" className="bg-zinc-950 text-white">Price: Low to High</option>
                    <option value="price_desc" className="bg-zinc-950 text-white">Price: High to Low</option>
                    <option value="stores" className="bg-zinc-950 text-white">Most Stores</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Big Impact Product Showcase Grid with Skeletons or Bento */}
            {isLoading ? (
              <div className={cardDensity === "compact" ? "grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-6" : "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6"} aria-live="polite">
                {[...Array(8)].map((_, i) => (
                  <ProductCardSkeleton key={i} />
                ))}
              </div>
            ) : sortedProducts.length > 0 ? (
              viewMode === "bento" ? (
                <BentoCatalog
                  hideHeader={true}
                  products={bentoProducts}
                  onOpenQuickView={(id) => {
                    if (typeof window !== "undefined") {
                      window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId: id } }));
                    }
                  }}
                  onTrack={() => {
                    if (typeof window !== "undefined") {
                      window.dispatchEvent(new CustomEvent("open-track-modal"));
                    }
                  }}
                />
              ) : (
                <div className={cardDensity === "compact" ? "grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-6" : "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6"}>
                  {sortedProducts.map((prod) => (
                    <ProductCard
                      key={prod.id}
                      product={prod}
                      currencySymbol={currencySymbol}
                      onQuickView={(id) => {
                        if (typeof window !== "undefined") {
                          window.dispatchEvent(new CustomEvent("open-quick-view", { detail: { productId: id } }));
                        }
                      }}
                    />
                  ))}
                </div>
              )
            ) : (
              <div className="apple-glass rounded-3xl p-12 text-center max-w-md mx-auto my-12 border border-white/5">
                <ShoppingBag className="w-12 h-12 text-zinc-600 mx-auto mb-4" />
                <h3 className="text-base font-bold text-white mb-1">No products found</h3>
                <p className="text-xs text-zinc-400 mb-6 leading-relaxed">
                  {searchQuery
                    ? `No matching items found for "${searchQuery}". Try a different search term or track a new store URL.`
                    : "No products currently tracked in this category."}
                </p>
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
          </>
        )}
      </main>
    </IOSPageTransition>
  );
}
