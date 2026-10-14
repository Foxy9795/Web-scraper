"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ProductHeader } from "@/components/detail/ProductHeader";
import { HistorySection } from "@/components/detail/HistorySection";
import { StoreListings } from "@/components/detail/StoreListings";
import { buildDetailModel } from "@/components/detail/model";
import { detailKind } from "@/components/detail/format";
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
import { ArrowLeft, Loader2, PackageSearch, Trash2 } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

interface ProductDetailClientProps {
  productId: number;
}

export default function ProductDetailClient({ productId }: ProductDetailClientProps) {
  const router = useRouter();
  const id = productId;
  const { currency, currencySymbol, convertPrice, convertOrNative } = useCurrency();
  const { theme, themeConfig, animationStyle, playClickSound } = useSettings();
  const kind = detailKind(theme);

  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<{ notFound: boolean } | null>(null);
  const [isDiscovering, setIsDiscovering] = useState(false);
  const [discoveryStatus, setDiscoveryStatus] = useState<string | null>(null);
  const [discoveryLinks, setDiscoveryLinks] = useState<{ store: string; url: string }[]>([]);
  const [isRescraping, setIsRescraping] = useState(false);
  const [rescrapeFeedback, setRescrapeFeedback] = useState<string | null>(null);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [selectedListing, setSelectedListing] = useState<StoreListing | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let alive = true;
    setIsLoading(true);
    setLoadError(null);
    fetchProductDetail(id, currency)
      .then((data) => {
        if (alive) setProduct(data);
      })
      .catch((e: { status?: number }) => {
        if (alive) setLoadError({ notFound: e?.status === 404 });
      })
      .finally(() => {
        if (alive) setIsLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [id, currency, reloadKey]);

  const model = useMemo(
    () => (product ? buildDetailModel(product, currency, convertPrice, convertOrNative) : null),
    [product, currency, convertPrice, convertOrNative],
  );

  const handleRescrape = async () => {
    playClickSound();
    setIsRescraping(true);
    setRescrapeFeedback("Checking the price at each linked store...");
    try {
      const res = await triggerProductRescrape(undefined, id);
      setRescrapeFeedback(
        res && res.refreshed_count > 0
          ? `Done. ${res.refreshed_count} ${res.refreshed_count === 1 ? "store" : "stores"} returned a fresh price.`
          : "Done. No store returned a new price this time.",
      );
    } catch (e) {
      setRescrapeFeedback(e instanceof Error && e.message ? `The check did not finish: ${e.message}` : "The check did not finish.");
    }
    try {
      setProduct(await fetchProductDetail(id, currency, true));
    } catch {
      /* keep what is on screen */
    }
    setIsRescraping(false);
    setTimeout(() => setRescrapeFeedback(null), 8000);
  };

  const handleAutoDiscover = async () => {
    playClickSound();
    setIsDiscovering(true);
    setDiscoveryStatus("Searching other stores for this product...");
    try {
      const res = await discoverStoresForProduct(id);
      const tel = res.telemetry;
      const count = res.discovered_count ?? 0;
      const searched = tel?.stores_scanned_count || tel?.stores_in_scope;
      const duration = tel?.scan_duration_seconds ? ` in ${Math.round(tel.scan_duration_seconds)}s` : "";
      setDiscoveryLinks(tel?.check_in_your_browser || []);
      const found =
        count > 0
          ? `Found and linked ${count} new store ${count === 1 ? "listing" : "listings"}, each read from its own product page.`
          : "No new listings found: every store that could be searched is already linked or sells a different product.";
      setDiscoveryStatus(`Searched ${searched ? searched + " stores" : "other stores"}${duration}. ${found}`);
      setProduct(await fetchProductDetail(id, currency));
    } catch (e) {
      setDiscoveryStatus(e instanceof Error && e.message ? `The search did not finish: ${e.message}` : "The search did not finish.");
    } finally {
      setIsDiscovering(false);
      setTimeout(() => setDiscoveryStatus(null), 30000);
      setTimeout(() => setDiscoveryLinks([]), 120000);
    }
  };

  const handleDeleteProduct = async () => {
    playClickSound();
    setIsDeleting(true);
    setActionError(null);
    try {
      await deleteProduct(id);
      invalidateCache();
      setShowDeleteModal(false);
      router.push("/");
      router.refresh();
    } catch (err) {
      setIsDeleting(false);
      setShowDeleteModal(false);
      setActionError(err instanceof Error && err.message ? err.message : "Could not remove this product.");
    }
  };

  const springTransition =
    animationStyle === "playful"
      ? { type: "spring" as const, stiffness: themeConfig.springConfig.stiffness, damping: themeConfig.springConfig.damping, mass: themeConfig.springConfig.mass }
      : animationStyle === "silky"
      ? { duration: 0.25, ease: [0.16, 1, 0.3, 1] as [number, number, number, number] }
      : { duration: 0.08 };

  if (isLoading && !product) {
    return (
      <main id="product-main" className="pd" aria-busy="true">
        <div role="status" className="pd-panel flex items-center justify-center gap-3 py-16">
          <Loader2 className="w-5 h-5 animate-spin text-[var(--accent-text)]" aria-hidden="true" />
          <span className="text-sm font-semibold pd-fg">Loading this product...</span>
        </div>
      </main>
    );
  }

  if (!product || !model) {
    return (
      <main id="product-main" className="pd">
        <div className="pd-panel max-w-md mx-auto text-center py-12" role={loadError?.notFound ? undefined : "alert"}>
          <PackageSearch className="w-10 h-10 mx-auto mb-3 pd-muted" aria-hidden="true" />
          <h1 className="text-xl font-extrabold pd-fg">{loadError?.notFound ? "Product not found" : "Could not load this product"}</h1>
          <p className="text-sm pd-muted mt-2 mb-5">
            {loadError?.notFound
              ? "It has not been tracked yet, or it was removed."
              : "PriceHound could not be reached. Check that the app is running, then try again."}
          </p>
          <div className="flex justify-center gap-2">
            {!loadError?.notFound && (
              <button type="button" className="pd-btn-quiet" onClick={() => setReloadKey((k) => k + 1)}>
                Try again
              </button>
            )}
            <Link href="/" className="pd-btn">
              Back to the catalog
            </Link>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main id="product-main" className="pd">
      <div className="flex items-center justify-between gap-3 mb-6">
        <button
          type="button"
          className="pd-btn-quiet"
          onClick={() => {
            playClickSound();
            if (typeof window !== "undefined" && window.history.length > 1) router.back();
            else router.push("/");
          }}
        >
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>Catalog</span>
        </button>
        <button
          type="button"
          className="pd-btn-quiet pd-btn-danger"
          onClick={() => {
            playClickSound();
            setShowDeleteModal(true);
          }}
        >
          <Trash2 className="w-4 h-4" aria-hidden="true" />
          <span>Stop tracking</span>
        </button>
      </div>

      {actionError && (
        <div role="alert" className="pd-note pd-note--warn mb-4">
          {actionError}
        </div>
      )}

      <ProductHeader
        product={product}
        model={model}
        kind={kind}
        onInspect={() => {
          if (model.best) setSelectedListing(model.best.listing);
        }}
      />

      <HistorySection
        history={product.price_history}
        currencySymbol={currencySymbol}
        model={model}
        isRescraping={isRescraping}
        feedback={rescrapeFeedback}
        onRescrape={handleRescrape}
      />

      <StoreListings
        kind={kind}
        model={model}
        isDiscovering={isDiscovering}
        discoveryStatus={discoveryStatus}
        discoveryLinks={discoveryLinks}
        onDiscover={handleAutoDiscover}
        onSelect={setSelectedListing}
      />

      <VariantMatrixCard productId={Number(id)} />

      <section className="mt-12">
        <IntelligenceSuite productId={id} />
      </section>

      <ListingProvenanceModal
        selectedListing={selectedListing}
        product={product}
        currency={currency}
        currencySymbol={currencySymbol}
        themeConfig={themeConfig}
        springTransition={springTransition}
        onClose={() => setSelectedListing(null)}
      />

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
  );
}
