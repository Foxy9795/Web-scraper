"use client";

import { playCardExit } from "@/lib/cardMorph";
import { SizePicker } from "@/components/SizePicker";
import { showAppleToast } from "@/components/AppleToast";
import React, { useState, useEffect, useRef } from "react";
import { isBestCandidate, newestRead } from "@/lib/listingStatus";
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
import { StoredInsightsCard } from "@/components/StoredInsightsCard";
import { useScrapeJob } from "@/hooks/useScrapeJob";
import {
  ProductDetail,
  StoreListing,
  fetchProductDetail,
  peekProductDetail,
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
  useEffect(() => {
    router.prefetch("/"); // the catalog is ready before "Catalog" is pressed, so leaving the page is instant
  }, [router]);
  const id = productId;
  const { currency, currencySymbol, convertPrice } = useCurrency();
  const { themeConfig, animationStyle, backgroundColor, playClickSound } = useSettings();
  const isLightMode = isColorLight(backgroundColor);

  const [product, setProduct] = useState<ProductDetail | null>(() => peekProductDetail(productId, currency));
  const [isLoading, setIsLoading] = useState(() => peekProductDetail(productId, currency) === null);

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

  // Readings made while this page is open (the browser extension's, the scheduler's) show up without a reload: when the tab is looked at again and once a minute while it is visible.
  useEffect(() => {
    if (!id) return undefined;
    const refetch = () => {
      if (document.visibilityState === "visible") fetchProductDetail(id, currency, true).then(setProduct).catch(() => {});
    };
    const timer = window.setInterval(refetch, 60_000);
    document.addEventListener("visibilitychange", refetch);
    window.addEventListener("focus", refetch);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refetch);
      window.removeEventListener("focus", refetch);
    };
  }, [id, currency]);

  // Re-scrape and discovery are background jobs on the server: they keep running when this page is closed, and coming back re-attaches to them.
  // A store that arrives (found / re-read) refreshes the page's data at most every 2.5 s so rows appear while the job is still going.
  const [nowMs] = useState(() => Date.now());      // read once: the clock is not read during render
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
      showAppleToast({ type: "error", message: err.message || "Failed to delete product" });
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
    // 0 = stock confirmed, 1 = stock not stated, 2 = out of stock: a consistent order (the old test sent null-vs-false the same way in both directions)
    const stockRank = (l: typeof a) => (l.in_stock === false ? 2 : String(l.stock_status || "").toLowerCase() === "unknown" ? 1 : 0);
    if (stockRank(a) !== stockRank(b)) return stockRank(a) - stockRank(b);
    // only a stock record that contradicts itself is pushed down: an unverified price still sorts by price (the cheapest in-stock store leads, as the table's LOWEST PRICE badge says)
    const aDoubtful = a.availability_detail === "conflicting";
    const bDoubtful = b.availability_detail === "conflicting";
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

  // the same rule as the LOWEST PRICE row of the table (listingStatus.isBestCandidate): a stale or failed row is never named the cheapest
  const newestReadAt = newestRead(sortedListings);
  const bestListing = sortedListings.find((l) => isBestCandidate(l, nowMs, newestReadAt)) || sortedListings.find((l) => l.in_stock && !l.price_unverified && l.availability_detail !== "conflicting" && (l.native_price || l.converted_price)) || sortedListings.find((l) => !l.price_unverified) || sortedListings[0];

  return (
    <>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 selection:bg-emerald-500 selection:text-black">
        
        {/* Apple Top Actions Bar */}
        <div data-stage className="flex items-center justify-between gap-4 mb-6">
          <button
            type="button"
            aria-label="Back to catalog"
            onClick={() => {
              playClickSound();
              const leave = () => {
                if (typeof window !== "undefined" && window.history.length > 1) router.back();
                else router.push("/");
              };
              // the picture shrinks back into its catalog card before the page is left
              playCardExit(product.id, document.querySelector<HTMLElement>("[data-hero-box]"), document.querySelector<HTMLElement>("[data-hero-column]"), leave);
            }}
            className="apple-button inline-flex bg-[var(--surface-elevated)] border border-[var(--border-hover)] text-[var(--foreground)] shadow-sm backdrop-blur items-center gap-2 px-4 py-2 rounded-full text-xs font-semibold shadow-sm cursor-pointer"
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
            className="apple-button inline-flex bg-[var(--pill-bg)] border border-[var(--border)] backdrop-blur items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium text-zinc-400 hover:text-rose-300 hover:border-rose-500/30 transition-colors shadow-sm"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Remove Product</span>
          </motion.button>
        </div>

        <div data-stage><PossibleMatchesBanner productId={Number(id)} storeCount={product.listings.length} /></div>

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

        <SizePicker productId={Number(id)} listings={product.listings} onChanged={() => fetchProductDetail(id, currency, true).then(setProduct).catch(() => {})} />

        {/* 2. Modular 90-Day Price History Chart & Re-Scrape Action */}
        <div data-stage>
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
        </div>

        {/* 3. Modular Store Comparison Matrix Table & Visual Retailer Cards */}
        <div data-stage>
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
        </div>

        {/* 3.2. Volume tiers, stated-coupon price, review trend, unit cost and the price-match dossier: stored data only */}
        <div data-stage><StoredInsightsCard productId={Number(id)} listingCount={sortedListings.length} /></div>

        {/* 3.5. Stitch AI Intelligence Suite & Multi-Market Radars */}
        <section data-stage className="mt-4">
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
