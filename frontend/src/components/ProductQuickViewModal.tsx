"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { X, ExternalLink, Bell, ArrowRight, ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { ProductDetail, fetchProductDetail } from "@/lib/api";
import { ProductImage } from "./ProductImage";
import { StoreLogo } from "./StoreLogo";
import { SetAlertModal } from "./SetAlertModal";
import { PriceChart } from "@/components/pricehound/PriceChart";
import { buildDetailModel } from "@/components/detail/model";
import { money, dateTime } from "@/components/detail/format";
import { describeHistory } from "@/lib/priceEvidence";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency } from "@/context/CurrencyContext";
import { cleanStoreUrl } from "@/lib/urlUtils";

interface ProductQuickViewModalProps {
  productId: number | null;
  onClose: () => void;
}

export const ProductQuickViewModal: React.FC<ProductQuickViewModalProps> = ({ productId, onClose }) => {
  const { animationStyle, imageStagingStyle, playClickSound } = useSettings();
  const isWhiteStaging = imageStagingStyle === "scraped-white";
  const { currency, convertPrice, convertOrNative } = useCurrency();

  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [isAlertOpen, setIsAlertOpen] = useState(false);
  const [activeImageIndex, setActiveImageIndex] = useState(0);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!productId) {
      setDetail(null);
      setFailed(false);
      return;
    }
    let alive = true;
    setActiveImageIndex(0);
    setIsLoading(true);
    setFailed(false);
    fetchProductDetail(productId, currency)
      .then((data) => alive && setDetail(data))
      .catch(() => alive && (setDetail(null), setFailed(true)))
      .finally(() => alive && setIsLoading(false));
    return () => {
      alive = false;
    };
  }, [productId, currency]);

  // Escape closes (unless the alert form is on top, it handles its own), the page behind stays put, focus moves in and comes back.
  useEffect(() => {
    if (!productId) return;
    const opener = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isAlertOpen) onClose();
      if (e.key === "Tab" && dialogRef.current && !isAlertOpen) {
        const f = dialogRef.current.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])');
        if (f.length === 0) return;
        if (e.shiftKey && document.activeElement === f[0]) {
          e.preventDefault();
          f[f.length - 1].focus();
        } else if (!e.shiftKey && document.activeElement === f[f.length - 1]) {
          e.preventDefault();
          f[0].focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const t = setTimeout(() => dialogRef.current?.focus(), 0);
    return () => {
      clearTimeout(t);
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
      opener?.focus?.();
    };
  }, [productId, onClose, isAlertOpen]);

  const model = useMemo(() => (detail ? buildDetailModel(detail, currency, convertPrice, convertOrNative) : null), [detail, currency, convertPrice, convertOrNative]);

  const images = detail ? (detail.images && detail.images.length > 0 ? detail.images : detail.image_url ? [detail.image_url] : []) : [];
  const activeImageUrl = images[activeImageIndex] || detail?.image_url;

  return (
    <AnimatePresence>
      {productId && (
        <motion.div
          key="quickview-modal-root"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 overflow-y-auto"
        >
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} onClick={onClose} className="fixed inset-0 bg-black/70 backdrop-blur-md" />

          <motion.div
            ref={dialogRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="quickview-title"
            tabIndex={-1}
            initial={{ opacity: 0, scale: 0.96, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 12 }}
            transition={animationStyle === "reduced" ? { duration: 0.05 } : { type: "spring", stiffness: 380, damping: 28 }}
            className="relative w-full max-w-2xl bg-[var(--surface)] text-[var(--foreground)] rounded-3xl p-5 sm:p-8 shadow-2xl border border-[var(--border)] overflow-hidden z-10 max-h-[92vh] flex flex-col outline-none"
          >
            <div className="flex items-center justify-between pb-4 border-b border-[var(--border)] mb-5">
              <span className="pd-eyebrow">Quick view</span>
              <button type="button" aria-label="Close the quick view" onClick={() => { playClickSound(); onClose(); }} className="p-2 -m-1 rounded-full text-[var(--foreground-muted)] hover:text-[var(--foreground)]">
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>

            {isLoading ? (
              <div role="status" className="py-20 flex flex-col items-center justify-center gap-3 text-[var(--foreground-muted)]">
                <Loader2 className="w-6 h-6 animate-spin text-[var(--accent-text)]" aria-hidden="true" />
                <span className="text-sm">Loading this product...</span>
                <h2 id="quickview-title" className="sr-only">Quick view</h2>
              </div>
            ) : failed || !detail || !model ? (
              <div role="alert" className="py-14 text-center">
                <h2 id="quickview-title" className="text-lg font-extrabold">Could not load this product</h2>
                <p className="text-sm text-[var(--foreground-muted)] mt-2">PriceHound could not be reached. Close this and try again.</p>
              </div>
            ) : (
              <div className="flex-1 overflow-y-auto pr-1 space-y-6">
                <div className="flex flex-col sm:flex-row gap-5 items-start">
                  <div
                    className={`w-28 h-28 sm:w-36 sm:h-36 rounded-2xl p-2 flex items-center justify-center flex-shrink-0 relative overflow-hidden border border-[var(--border)] ${isWhiteStaging ? "bg-white" : "bg-[var(--surface-elevated)]"}`}
                  >
                    <ProductImage key={activeImageUrl} src={activeImageUrl} alt={`${detail.title}, photo ${activeImageIndex + 1}`} category={detail.category} transparent={false} className="w-full h-full object-contain" />
                    {images.length > 1 && (
                      <>
                        <button type="button" aria-label="Previous photo" onClick={() => setActiveImageIndex((p) => (p > 0 ? p - 1 : images.length - 1))} className="absolute left-1 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-black/70 text-white flex items-center justify-center">
                          <ChevronLeft className="w-4 h-4" aria-hidden="true" />
                        </button>
                        <button type="button" aria-label="Next photo" onClick={() => setActiveImageIndex((p) => (p < images.length - 1 ? p + 1 : 0))} className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-black/70 text-white flex items-center justify-center">
                          <ChevronRight className="w-4 h-4" aria-hidden="true" />
                        </button>
                      </>
                    )}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-semibold uppercase tracking-wider text-[var(--foreground-muted)] mb-1.5">
                      {detail.category}
                      {detail.brand ? ` · ${detail.brand}` : ""}
                    </div>
                    <h2 id="quickview-title" className="text-lg font-extrabold leading-snug mb-3 line-clamp-3">{detail.title}</h2>
                    <div className="mb-3">
                      {model.best?.price ? (
                        <>
                          <div className="text-xs text-[var(--foreground-muted)]">Lowest price right now at {model.best.listing.store_name}</div>
                          <div className="pd-price text-3xl mt-1">{money(model.best.price)}</div>
                        </>
                      ) : (
                        <>
                          <div className="text-2xl font-black">No price yet</div>
                          {model.noBestReason && <p className="text-sm text-[var(--foreground-muted)] mt-1">{model.noBestReason}</p>}
                        </>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button type="button" onClick={() => setIsAlertOpen(true)} className="pd-btn-quiet min-h-9">
                        <Bell className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Set a price alert</span>
                      </button>
                      <Link href={`/products/${detail.id}`} onClick={onClose} className="pd-btn min-h-9">
                        <span>Full page and history</span>
                        <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                  </div>
                </div>

                <div>
                  <PriceChart data={model.series} currency={model.best?.price?.currency ?? currency} />
                  <p className="text-xs text-[var(--foreground-muted)] mt-2">{describeHistory(model.evidence)}{model.historyFromOtherStore ? ` These readings are from ${model.historyFromOtherStore}.` : ""}</p>
                </div>

                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--foreground-muted)] mb-3">
                    Prices at {detail.listings.length} {detail.listings.length === 1 ? "store" : "stores"}
                  </h3>
                  <div className="space-y-2">
                    {model.rows.length > 0 ? (
                      model.rows.map((r) => (
                        <div key={r.listing.id} className="rounded-2xl p-3.5 flex items-center justify-between gap-3 border border-[var(--border)] bg-[var(--surface-elevated)]">
                          <div className="flex items-center gap-3 min-w-0">
                            <StoreLogo domain={r.listing.store_domain} name={r.listing.store_name} className="w-8 h-8 rounded-xl object-contain bg-white p-1" />
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="text-sm font-bold truncate">{r.listing.store_name}</span>
                                <span className={`pd-chip ${r.stock === "out_of_stock" ? "pd-chip--warn" : "pd-chip--flat"} !py-0`}>
                                  {r.stock === "in_stock" ? "In stock" : r.stock === "out_of_stock" ? "Out of stock" : "Stock not stated"}
                                </span>
                              </div>
                              <span className="text-xs text-[var(--foreground-muted)]">checked {dateTime(r.checkedAt)}</span>
                            </div>
                          </div>
                          <div className="flex items-center gap-3 flex-shrink-0">
                            <span className="text-base font-extrabold tabular-nums">{r.price ? money(r.price) : <span className="text-sm text-[var(--foreground-muted)] font-semibold">No price yet</span>}</span>
                            <a
                              href={cleanStoreUrl(r.listing.url)}
                              target="_blank"
                              rel="noopener noreferrer"
                              referrerPolicy="no-referrer"
                              className="p-2.5 rounded-xl border border-[var(--border)] text-[var(--foreground-muted)] hover:text-[var(--foreground)] hover:border-[var(--accent)]"
                              aria-label={`Open ${r.listing.store_name} (opens in a new tab)`}
                            >
                              <ExternalLink className="w-4 h-4" aria-hidden="true" />
                            </a>
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="p-6 text-center text-[var(--foreground-muted)] text-sm">No store is linked to this product yet.</div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </motion.div>

          {detail && model && (
            <SetAlertModal
              isOpen={isAlertOpen}
              onClose={() => setIsAlertOpen(false)}
              productId={detail.id}
              productName={detail.title}
              currentPrice={model.best?.price?.value}
              currency={model.best?.price?.currency ?? currency}
            />
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
};
