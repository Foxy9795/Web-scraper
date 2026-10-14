"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, FolderPlus, Bell, Heart, Info, Package, Share2, ZoomIn, Check } from "lucide-react";
import { API_BASE, ProductDetail, getAuthHeaders } from "@/lib/api";
import { ProductImage } from "@/components/ProductImage";
import { AddToGroupModal } from "@/components/AddToGroupModal";
import { ImageZoomModal } from "@/components/ImageZoomModal";
import { SetAlertModal } from "@/components/SetAlertModal";
import { useSettings } from "@/context/SettingsContext";
import { PriceSummary } from "./PriceSummary";
import type { DetailModel } from "./model";
import type { DetailKind } from "./format";

interface Props {
  product: ProductDetail;
  model: DetailModel;
  kind: DetailKind;
  onInspect: () => void;
}

export function ProductHeader({ product, model, kind, onInspect }: Props) {
  const { imageStagingStyle, playClickSound } = useSettings();
  const [active, setActive] = useState(0);
  const [zoom, setZoom] = useState(false);
  const [bundleOpen, setBundleOpen] = useState(false);
  const [alertOpen, setAlertOpen] = useState(false);
  const [inWishlist, setInWishlist] = useState(false);
  const [wishBusy, setWishBusy] = useState(false);
  const [wishError, setWishError] = useState<string | null>(null);
  const [shareState, setShareState] = useState<"idle" | "copied" | "failed">("idle");

  const images = useMemo(() => {
    if (product.images && product.images.length > 0) return product.images;
    return product.image_url ? [product.image_url] : [];
  }, [product.images, product.image_url]);
  const current = images[active] || product.image_url;
  const many = images.length > 1;
  const whiteStage = imageStagingStyle === "scraped-white";

  // Is it already in the wishlist? (the button used to start as "Wishlist" even for a saved product)
  useEffect(() => {
    let alive = true;
    fetch(`${API_BASE}/wishlist`, { headers: getAuthHeaders() })
      .then((r) => (r.ok ? r.json() : []))
      .then((items) => {
        if (alive && Array.isArray(items)) setInWishlist(items.some((i: { product_id?: number }) => i.product_id === product.id));
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [product.id]);

  const toggleWishlist = async () => {
    playClickSound();
    setWishBusy(true);
    setWishError(null);
    try {
      const res = inWishlist
        ? await fetch(`${API_BASE}/wishlist/${product.id}`, { method: "DELETE", headers: getAuthHeaders() })
        : await fetch(`${API_BASE}/wishlist`, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...getAuthHeaders() },
            body: JSON.stringify({ product_id: product.id }),
          });
      if (res.ok) setInWishlist(!inWishlist);
      else setWishError(res.status === 401 ? "Sign in to use the wishlist." : "Could not update the wishlist.");
    } catch {
      setWishError("Could not reach PriceHound to update the wishlist.");
    } finally {
      setWishBusy(false);
    }
  };

  const share = async () => {
    playClickSound();
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/share/price/${product.id}`);
      setShareState("copied");
    } catch {
      setShareState("failed");
    }
    setTimeout(() => setShareState("idle"), 2500);
  };

  const best = model.best;
  const actions = (
    <>
      <button type="button" className="pd-btn-quiet" onClick={() => { playClickSound(); setAlertOpen(true); }}>
        <Bell className="w-4 h-4" aria-hidden="true" />
        <span>Set a price alert</span>
      </button>
      <button type="button" className="pd-btn-quiet" aria-pressed={inWishlist} disabled={wishBusy} onClick={toggleWishlist}>
        <Heart className={`w-4 h-4 ${inWishlist ? "fill-current" : ""}`} aria-hidden="true" />
        <span>{inWishlist ? "In your wishlist" : "Add to wishlist"}</span>
      </button>
      <button type="button" className="pd-btn-quiet" onClick={() => { playClickSound(); setBundleOpen(true); }}>
        <FolderPlus className="w-4 h-4" aria-hidden="true" />
        <span>Add to a bundle</span>
      </button>
      <button type="button" className="pd-btn-quiet" onClick={share}>
        {shareState === "copied" ? <Check className="w-4 h-4" aria-hidden="true" /> : <Share2 className="w-4 h-4" aria-hidden="true" />}
        <span role="status">{shareState === "copied" ? "Link copied" : shareState === "failed" ? "Could not copy" : "Share price chart"}</span>
      </button>
      {best && (
        <button type="button" className="pd-btn-quiet" onClick={() => { playClickSound(); onInspect(); }}>
          <Info className="w-4 h-4" aria-hidden="true" />
          <span>Where this price came from</span>
        </button>
      )}
    </>
  );

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-10 mb-8">
      <div className="lg:col-span-5 min-w-0">
        <div
          className={`relative w-full max-w-[520px] mx-auto rounded-3xl ${current ? "aspect-square" : "aspect-[16/9] lg:aspect-square"} border border-[var(--border)] overflow-hidden flex items-center justify-center p-6`}
          style={{ background: whiteStage ? "#ffffff" : "var(--surface-elevated)" }}
        >
          {current ? (
            <ProductImage
              key={current}
              src={current}
              alt={`${product.title}, photo ${active + 1} of ${images.length}`}
              category={product.category}
              className="max-h-full max-w-full object-contain"
              containerClassName="w-full h-full flex items-center justify-center"
            />
          ) : (
            <div className="flex flex-col items-center gap-2 text-center pd-muted">
              <Package className="w-12 h-12 opacity-70" aria-hidden="true" />
              <span className="text-sm font-semibold">No photo yet</span>
              <span className="text-xs max-w-[14rem]">The store pages we read did not give a usable product photo.</span>
            </div>
          )}
          {current && (
            <button
              type="button"
              aria-label="Zoom in on the photo"
              onClick={() => { playClickSound(); setZoom(true); }}
              className="absolute top-3 right-3 w-10 h-10 rounded-full bg-black/70 text-white border border-white/25 flex items-center justify-center"
            >
              <ZoomIn className="w-4 h-4" aria-hidden="true" />
            </button>
          )}
          {many && (
            <>
              <button type="button" aria-label="Previous photo" onClick={() => setActive((i) => (i > 0 ? i - 1 : images.length - 1))} className="absolute left-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-black/70 text-white border border-white/25 flex items-center justify-center">
                <ChevronLeft className="w-5 h-5" aria-hidden="true" />
              </button>
              <button type="button" aria-label="Next photo" onClick={() => setActive((i) => (i < images.length - 1 ? i + 1 : 0))} className="absolute right-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-black/70 text-white border border-white/25 flex items-center justify-center">
                <ChevronRight className="w-5 h-5" aria-hidden="true" />
              </button>
            </>
          )}
        </div>
        {many && (
          <div className="mt-3 flex gap-2 overflow-x-auto pb-1 justify-center" role="group" aria-label="Product photos">
            {images.map((url, i) => (
              <button
                key={url}
                type="button"
                aria-label={`Show photo ${i + 1}`}
                aria-pressed={i === active}
                onClick={() => setActive(i)}
                className={`w-16 h-16 shrink-0 rounded-xl border p-1 bg-[var(--surface-elevated)] ${i === active ? "border-[var(--accent)] border-2" : "border-[var(--border)]"}`}
              >
                <ProductImage src={url} alt="" category={product.category} className="w-full h-full object-contain" containerClassName="w-full h-full flex items-center justify-center" />
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="lg:col-span-7 min-w-0">
        <div className="flex flex-wrap items-center gap-2 mb-3">
          {product.category && <span className="pd-chip pd-chip--accent uppercase tracking-wide">{product.category}</span>}
          {product.brand && <span className="pd-chip pd-chip--flat">{product.brand}</span>}
        </div>
        <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight leading-tight text-[var(--foreground)] break-words">{product.title}</h1>
        <PriceSummary kind={kind} model={model} actions={actions} />
        {wishError && <p role="alert" className="text-sm text-[var(--tone-up)] mt-1">{wishError}</p>}
      </div>

      <AddToGroupModal
        isOpen={bundleOpen}
        onClose={() => setBundleOpen(false)}
        product={{ id: product.id, title: product.title, price: best?.price?.converted ? best.price.value : undefined, image_url: product.image_url }}
      />
      <ImageZoomModal isOpen={zoom} onClose={() => setZoom(false)} images={images} initialIndex={active} productTitle={product.title} category={product.category} />
      <SetAlertModal
        isOpen={alertOpen}
        onClose={() => setAlertOpen(false)}
        productId={product.id}
        productName={product.title}
        currentPrice={best?.price?.value}
        currency={best?.price?.currency}
      />
    </div>
  );
}
