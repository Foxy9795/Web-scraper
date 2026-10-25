"use client";

import React, { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import { ProductHero } from "@/components/ProductHero";
import { PriceHistorySection } from "@/components/PriceHistorySection";
import { StorePricingMatrix } from "@/components/StorePricingMatrix";
import { ListingProvenanceModal } from "@/components/ListingProvenanceModal";
import { DeleteProductModal } from "@/components/DeleteProductModal";
import dynamic from "next/dynamic";

// Loaded after the page itself (it is far down the page and brings its own charts and panels).
const IntelligenceSuite = dynamic(() => import("@/components/IntelligenceSuite").then((m) => m.IntelligenceSuite), {
  ssr: false,
  loading: () => <div className="h-40 rounded-3xl border border-white/10 bg-white/[0.02] animate-pulse" aria-hidden />,
});
import { JobProgress } from "@/components/JobProgress";
import { PossibleMatchesBanner } from "@/components/PossibleMatchesBanner";
import { DeliveryShippingCard } from "@/components/DeliveryShippingCard";
import { StoredInsightsCard } from "@/components/StoredInsightsCard";
import { useScrapeJob } from "@/hooks/useScrapeJob";
import {
  ProductDetail,
  StoreListing,
  fetchProductDetail,
  deleteProduct,
  invalidateCache,
} from "@/lib/api";
import { ArrowLeft, ShoppingBag, Trash2 } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings, isColorLight } from "@/context/SettingsContext";

interface ProductDetailClientProps {
  productId: number;
}

export default function ProductDetailClient({ productId }: ProductDetailClientProps) {
  const router = useRouter();
  const id = productId;
  const { currency, currencySymbol, convertPrice } = useCurrency();
  const { themeConfig, animationStyle, backgroundColor, playClickSound } = useSettings();
  const isLightMode = isColorLight(backgroundColor);

  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Deletion state
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // Selected Store Listing for Telemetry & Provenance Modal
  const [selectedListing, setSelectedListing] = useState<StoreListing | null>(null);

  const loadProduct = (initial = false) => {
    if (id) {
      if (initial) {
        setIsLoading(true);
      }
      fetchProductDetail(id, currency)
        .then((data) => setProduct(data))
        .catch((e) => console.error("Error fetching product detail:", e))
        .finally(() => setIsLoading(false));
    }
  };

  useEffect(() => {
    loadProduct(!product);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the product id or currency changes; adding product would refetch each time it loads.
  }, [id, currency]);

  // Re-scrape and discovery are background jobs on the server: they keep running when this page is closed, and coming back re-attaches to them.
  // A store that arrives (found / re-read) refreshes the page's data at most every 2.5 s so rows appear while the job is still going.
  const lastRefresh = useRef(0);
  const refreshWhileRunning = (event: { type: string }) => {
    if (!["store_found", "store_done", "finished"].includes(event.type)) return;
    const now = Date.now();
    if (event.type !== "finished" && now - lastRefresh.current < 2500) return;
    lastRefresh.current = now;
    fetchProductDetail(id, currency, true).then(setProduct).catch(() => {});
  };
  const rescrapeJob = useScrapeJob(id, "rescrape", refreshWhileRunning);
  const discoverJob = useScrapeJob(id, "discover", refreshWhileRunning);
  const discoveryLinks: { store: string; url: string }[] = discoverJob.running
    ? []
    : ((discoverJob.job?.result?.telemetry?.check_in_your_browser as { store: string; url: string }[] | undefined) ?? []);

  const handleRescrape = () => {
    playClickSound();
    void rescrapeJob.start();
  };

  const handleAutoDiscover = () => {
    playClickSound();
    void discoverJob.start();
  };

  useEffect(() => {
    if (product?.title) document.title = `${product.title} | PriceHound`;
  }, [product?.title]);

  const handleDeleteProduct = async () => {
    playClickSound();
    setIsDeleting(true);
    try {
      await deleteProduct(id);
      invalidateCache();
      setShowDeleteModal(false);
      router.push("/");
      router.refresh();
    } catch (err: any) {
      console.error("Failed to delete product", err);
      setIsDeleting(false);
      alert(err.message || "Failed to delete product");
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

  if (isLoading) {
    // Same outer layout as the loaded page (top bar, hero, cards), so the height does not collapse and then jump when the data arrives.
    return (
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 min-h-[100vh] selection:bg-emerald-500 selection:text-black" aria-busy="true">
        <div className="flex items-center justify-between gap-4 mb-6">
          <div className="h-9 w-40 rounded-full bg-white/10 animate-pulse" />
          <div className="h-9 w-28 rounded-full bg-white/10 animate-pulse" />
        </div>
        <div className="apple-glass rounded-3xl border border-white/10 p-6 sm:p-8 min-h-[22rem] flex items-center justify-center">
          <div className="flex items-center gap-3">
            <div className={`w-5 h-5 rounded-full border-2 ${themeConfig.accentBorder} border-t-transparent animate-spin`} />
            <span role="status" className="text-sm font-medium text-zinc-300">Loading live product prices...</span>
          </div>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="apple-glass rounded-3xl border border-white/10 h-64 animate-pulse" />
          <div className="apple-glass rounded-3xl border border-white/10 h-64 animate-pulse" />
        </div>
      </main>
    );
  }

  if (!product) {
    return (
      <div className="flex-1 flex items-center justify-center text-center p-6">
        <div className="apple-glass rounded-3xl p-10 max-w-sm w-full border border-white/10 shadow-2xl">
          <ShoppingBag className="w-10 h-10 text-zinc-600 mx-auto mb-3" />
          <h2 className="text-base font-bold text-white mb-1">Product Not Found</h2>
          <p className="text-xs text-zinc-400 mb-4">This product has not been tracked yet or was removed.</p>
          <Link href="/" className={`apple-button inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-semibold ${themeConfig.buttonPrimary}`}>
            Return to Catalog
          </Link>
        </div>
      </div>
    );
  }

  // Sort store listings by in-stock status and dynamically converted price (lowest in-stock first)
  const sortedListings = [...product.listings].sort((a, b) => {
    if (a.in_stock !== b.in_stock) {
      return a.in_stock ? -1 : 1;
    }
    const aDoubtful = !!a.price_unverified || a.availability_detail === "conflicting";
    const bDoubtful = !!b.price_unverified || b.availability_detail === "conflicting";
    if (aDoubtful !== bDoubtful) return aDoubtful ? 1 : -1;   // a price only a third-party reader reported never leads
    const aUsed = !!a.condition && a.condition !== "new";
    const bUsed = !!b.condition && b.condition !== "new";
    if (aUsed !== bUsed) return aUsed ? 1 : -1;      // a used / refurbished copy never leads the list or the hero price
    const aPrice = convertPrice(a.native_price ?? a.converted_price, a.native_currency || "USD", currency);
    const bPrice = convertPrice(b.native_price ?? b.converted_price, b.native_currency || "USD", currency);
    if (!aPrice && !bPrice) return 0;
    if (!aPrice) return 1;
    if (!bPrice) return -1;
    return aPrice - bPrice;
  });

  const bestListing = sortedListings.find((l) => l.in_stock && !l.price_unverified && l.availability_detail !== "conflicting" && (l.native_price || l.converted_price)) || sortedListings.find((l) => !l.price_unverified) || sortedListings[0];

  return (
    <>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 selection:bg-emerald-500 selection:text-black">
        
        {/* Apple Top Actions Bar */}
        <div className="flex items-center justify-between gap-4 mb-6">
          <button
            type="button"
            aria-label="Back to catalog"
            onClick={() => {
              playClickSound();
              if (typeof window !== "undefined" && window.history.length > 1) {
                router.back();
              } else {
                router.push("/");
              }
            }}
            className="apple-button apple-glass-pill inline-flex items-center gap-2 px-4 py-2 rounded-full text-xs font-medium text-zinc-300 hover:text-white shadow-sm cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Catalog</span>
          </button>

          <motion.button
            whileHover={animationStyle === "reduced" ? {} : { scale: 1.04 }}
            whileTap={animationStyle === "reduced" ? {} : { scale: 0.96 }}
            transition={springTransition}
            aria-label="Remove tracked product"
            onClick={() => {
              playClickSound();
              setShowDeleteModal(true);
            }}
            className="apple-button apple-glass-pill inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium text-rose-400 hover:text-rose-300 hover:border-rose-500/30 transition-colors shadow-sm"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Remove Product</span>
          </motion.button>
        </div>

        <PossibleMatchesBanner productId={Number(id)} storeCount={product.listings.length} />

        {/* 1. Modular Product Hero (Image + Ambient Spotlight + Lowest Price Spotlight) */}
        <ProductHero
          product={product}
          bestListing={bestListing}
          currency={currency}
          currencySymbol={currencySymbol}
          themeConfig={themeConfig}
          isLightMode={isLightMode}
          animationStyle={animationStyle}
          springTransition={springTransition}
          onInspectListing={setSelectedListing}
        />

        {/* 2. Modular 90-Day Price History Chart & Re-Scrape Action */}
        <PriceHistorySection
          priceHistory={product.price_history}
          stockEvents={product.stock_events}
          currencySymbol={currencySymbol}
          themeConfig={themeConfig}
          isRescraping={rescrapeJob.running}
          onCancel={() => void rescrapeJob.cancel()}
          unavailableStores={product.listings.filter((l) => l.in_stock === false || (l.condition && l.condition !== "new" && product.listings.some((o) => o.in_stock !== false && (!o.condition || o.condition === "new")))).map((l) => l.store_name)}
          jobPanel={
            <JobProgress
              kind="rescrape"
              job={rescrapeJob.job}
              events={rescrapeJob.events}
              running={rescrapeJob.running}
              finishedWhileAway={rescrapeJob.finishedWhileAway}
              error={rescrapeJob.error}
              accentText={themeConfig.accentText}
              accentBorder={themeConfig.accentBorder}
              onCancel={() => void rescrapeJob.cancel()}
              onDismiss={rescrapeJob.dismiss}
            />
          }
          onRescrape={handleRescrape}
        />

        {/* 3. Modular Store Comparison Matrix Table & Visual Retailer Cards */}
        <StorePricingMatrix
          sortedListings={sortedListings}
          product={product}
          currency={currency}
          currencySymbol={currencySymbol}
          themeConfig={themeConfig}
          animationStyle={animationStyle}
          springTransition={springTransition}
          isDiscovering={discoverJob.running}
          jobPanel={
            <JobProgress
              kind="discover"
              job={discoverJob.job}
              events={discoverJob.events}
              running={discoverJob.running}
              finishedWhileAway={discoverJob.finishedWhileAway}
              error={discoverJob.error}
              accentText={themeConfig.accentText}
              accentBorder={themeConfig.accentBorder}
              onCancel={() => void discoverJob.cancel()}
              onDismiss={discoverJob.dismiss}
            />
          }
          discoveryLinks={discoveryLinks}
          onAutoDiscover={handleAutoDiscover}
          onCancelDiscover={() => void discoverJob.cancel()}
          onSelectListing={setSelectedListing}
          onReload={() => fetchProductDetail(id, currency, true).then(setProduct).catch(() => {})}
        />

        {/* 3.1. Delivery, returns, reviews and the total cost to a saved address (stated figures + the person's own forwarding entries) */}
        <DeliveryShippingCard productId={Number(id)} listings={sortedListings} />

        {/* 3.2. Volume tiers, stated-coupon price, review trend, unit cost and the price-match dossier: stored data only */}
        <StoredInsightsCard productId={Number(id)} listingCount={sortedListings.length} />

        {/* 3.5. Stitch AI Intelligence Suite & Multi-Market Radars */}
        <section className="mt-12">
          <IntelligenceSuite productId={id} />
        </section>

        {/* 4. Modular Telemetry & Provenance Modal */}
        <ListingProvenanceModal
          selectedListing={selectedListing}
          product={product}
          currency={currency}
          currencySymbol={currencySymbol}
          themeConfig={themeConfig}
          springTransition={springTransition}
          onClose={() => setSelectedListing(null)}
        />

        {/* 5. Modular Product Deletion Modal */}
        <DeleteProductModal
          isOpen={showDeleteModal}
          productTitle={product.title}
          isDeleting={isDeleting}
          springTransition={springTransition}
          onClose={() => {
            playClickSound();
            setShowDeleteModal(false);
          }}
          onConfirmDelete={handleDeleteProduct}
        />
      </main>
    </>
  );
}
