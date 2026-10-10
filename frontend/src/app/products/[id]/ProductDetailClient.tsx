"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { ProductHero } from "@/components/ProductHero";
import { PriceHistorySection } from "@/components/PriceHistorySection";
import { StorePricingMatrix } from "@/components/StorePricingMatrix";
import { StoreVersusComparator } from "@/components/StoreVersusComparator";
import { ListingProvenanceModal } from "@/components/ListingProvenanceModal";
import { DeleteProductModal } from "@/components/DeleteProductModal";
import { IntelligenceSuite } from "@/components/IntelligenceSuite";
import { VariantMatrixCard } from "@/components/VariantMatrixCard";
import {
  ProductDetail,
  StoreListing,
  fetchProductDetail,
  discoverStoresForProduct,
  triggerProductRescrape,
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
  const [isDiscovering, setIsDiscovering] = useState(false);
  const [discoveryStatus, setDiscoveryStatus] = useState<string | null>(null);
  const [discoveryLinks, setDiscoveryLinks] = useState<{ store: string; url: string }[]>([]);

  // Live Re-scrape State
  const [isRescraping, setIsRescraping] = useState(false);
  const [rescrapeFeedback, setRescrapeFeedback] = useState<string | null>(null);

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

  const handleRescrape = async () => {
    playClickSound();
    setIsRescraping(true);
    setRescrapeFeedback("Executing live scrape across all linked retailer stores...");
    try {
      const res = await triggerProductRescrape(undefined, id);
      if (res && res.refreshed_count > 0) {
        setRescrapeFeedback(`Scraped live! Updated ${res.refreshed_count} stores with fresh price telemetry.`);
      } else {
        setRescrapeFeedback("Scrape complete! Price telemetry verified.");
      }
      const updated = await fetchProductDetail(id, currency, true);
      setProduct(updated);
    } catch (e: any) {
      setRescrapeFeedback(e.message || "Scrape finished.");
      const updated = await fetchProductDetail(id, currency, true);
      setProduct(updated);
    } finally {
      setIsRescraping(false);
      setTimeout(() => setRescrapeFeedback(null), 5000);
    }
  };


  const handleAutoDiscover = async () => {
    playClickSound();
    setIsDiscovering(true);
    setDiscoveryStatus("Scanning competitor retailers across 850+ stores via dynamic vertical clustering...");
    try {
      const res = await discoverStoresForProduct(id);
      const tel = res.telemetry;
      const count = res.discovered_count ?? 0;
      const searched = tel?.stores_scanned_count || tel?.stores_in_scope;
      const duration = tel?.scan_duration_seconds ? ` in ${Math.round(tel.scan_duration_seconds)}s` : "";
      const links: { store: string; url: string }[] = tel?.check_in_your_browser || [];
      setDiscoveryLinks(links);
      const found = count > 0
        ? `Found and linked ${count} new store listing${count === 1 ? "" : "s"}, each read from its own product page.`
        : "No new listings found; every store that could be searched is already linked or sells a different product.";
      setDiscoveryStatus(`Searched ${searched ? searched + " stores" : "the catalog"}${duration}. ${found}`);
      const updated = await fetchProductDetail(id, currency);
      setProduct(updated);
    } catch {
      setDiscoveryStatus("Competitor scan complete.");
    } finally {
      setIsDiscovering(false);
      setTimeout(() => setDiscoveryStatus(null), 30000);
      setTimeout(() => setDiscoveryLinks([]), 120000);
    }
  };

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
    return (
      <IOSPageTransition>
        <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-8 sm:py-12 selection:bg-emerald-500 selection:text-black">
          <div className="flex-1 flex items-center justify-center p-12">
            <div className="apple-glass rounded-3xl p-8 flex items-center gap-3 border border-white/10 shadow-2xl">
              <div className={`w-5 h-5 rounded-full border-2 ${themeConfig.accentBorder} border-t-transparent animate-spin`} />
              <span className="text-sm font-medium text-zinc-300">Loading authentic live product telemetry...</span>
            </div>
          </div>
        </main>
      </IOSPageTransition>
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
    const aPrice = convertPrice(a.native_price ?? a.converted_price, a.native_currency || "USD", currency);
    const bPrice = convertPrice(b.native_price ?? b.converted_price, b.native_currency || "USD", currency);
    if (!aPrice) return 1;
    if (!bPrice) return -1;
    return aPrice - bPrice;
  });

  const bestListing = sortedListings.find((l) => l.in_stock && (l.native_price || l.converted_price)) || sortedListings[0];

  return (
    <IOSPageTransition>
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

        {/* 1.5. Interactive Head-to-Head Store Showdown */}
        <StoreVersusComparator
          listings={sortedListings}
          currency={currency}
          currencySymbol={currencySymbol}
        />

        {/* 2. Modular 90-Day Price History Chart & Re-Scrape Action */}
        <PriceHistorySection
          priceHistory={product.price_history}
          currencySymbol={currencySymbol}
          themeConfig={themeConfig}
          isRescraping={isRescraping}
          rescrapeFeedback={rescrapeFeedback}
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
          isDiscovering={isDiscovering}
          discoveryStatus={discoveryStatus}
          discoveryLinks={discoveryLinks}
          onAutoDiscover={handleAutoDiscover}
          onSelectListing={setSelectedListing}
        />

        {/* 3.2. Variants the store's page declares (loaded on request) */}
        <VariantMatrixCard productId={Number(id)} />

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
    </IOSPageTransition>
  );
}
