"use client";

import React, { useEffect, useState } from "react";
import { Package } from "lucide-react";
import { getOptimizedImageUrl } from "../lib/api";
import { stagedSrc, stagedStatusUrl } from "../lib/stagedImage";

interface ProductImageProps {
  src?: string;
  alt: string;
  title?: string;
  category?: string;
  className?: string;
  containerClassName?: string;
  priority?: boolean;
  transparent?: boolean;
  /** Longest side to request from the proxy, in px (cards need ~640, not the 2500 px master). Omit for the full-size picture (zoom, hero). */
  maxWidth?: number;
  /** Called once when neither the proxied nor the original address could be loaded, so a gallery can drop this picture instead of showing a grey box. */
  onFailed?: (src: string) => void;
  /**
   * Show the staged picture (photo on the theme background, made by the backend) instead of the plain one. The container must have the theme background
   * (`var(--background)`) and no padding; no CSS shadow is added. Falls back to the plain photo when staging is not available.
   */
  staged?: { productId?: number; theme: string; size?: number };
}

export const ProductImage: React.FC<ProductImageProps> = ({
  src,
  alt,
  title,
  category,
  className = "max-h-full max-w-full object-contain",
  containerClassName = "w-full h-full flex items-center justify-center p-3 relative",
  transparent = false,
  maxWidth,
  priority,
  onFailed,
  staged,
}) => {
  const [hasError, setHasError] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const imgRef = React.useRef<HTMLImageElement>(null);
  // a cached picture can finish before React attaches onLoad
  useEffect(() => {
    if (imgRef.current?.complete && imgRef.current.naturalWidth > 0) setLoaded(true);
  }, [src]);
  const [triedFallback, setTriedFallback] = useState(false);
  const [stagedFailed, setStagedFailed] = useState(false);
  const [stagedVersion, setStagedVersion] = useState(1);
  const useStaged = Boolean(staged && src && !stagedFailed && stagedSrc(src, staged.productId, staged.theme, staged.size));
  const stagedTheme = staged?.theme;
  const stagedProduct = staged?.productId;
  const stagedSize = staged?.size ?? 640;

  // The first request returns the plain photo while the backend stages it: look once or twice more and swap in the staged file when it is ready.
  useEffect(() => {
    if (!useStaged || !src || !stagedTheme) return;
    let cancelled = false;
    const timers = [3500, 9000].map((ms) =>
      window.setTimeout(async () => {
        try {
          const res = await fetch(stagedStatusUrl(src, stagedProduct, stagedTheme, stagedSize));
          const data = res.ok ? await res.json() : null;
          if (!cancelled && data?.status === "ready") setStagedVersion(2);
        } catch {
          /* the plain photo stays */
        }
      }, ms)
    );
    return () => {
      cancelled = true;
      timers.forEach((t) => window.clearTimeout(t));
    };
  }, [useStaged, src, stagedProduct, stagedTheme, stagedSize]);

  if (!src || src.trim().length === 0 || hasError) {
    return (
      <div className={containerClassName}>
        <div className="flex flex-col items-center justify-center gap-2 text-zinc-500">
          <Package className="w-10 h-10 stroke-[1.5] opacity-60" />
          <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
            No photo available
          </span>
        </div>
      </div>
    );
  }

  const imageUrl = useStaged && staged
    ? stagedSrc(src, staged.productId, staged.theme, staged.size, stagedVersion)
    : triedFallback ? src : getOptimizedImageUrl(src, transparent, maxWidth);

  return (
    <div className={containerClassName}>
      {!loaded && <span aria-hidden="true" className="ph-skeleton absolute inset-3 rounded-xl" />}
      <img
        ref={imgRef}
        src={imageUrl}
        onLoad={() => setLoaded(true)}
        alt={alt || title || "Product image"}
        onError={() => {
          if (useStaged) {
            setStagedFailed(true);
            return;
          }
          if (!triedFallback && src) {
            setTriedFallback(true);
          } else {
            setHasError(true);
            if (src) onFailed?.(src);
          }
        }}
        className={`${useStaged ? `${className} transition-opacity duration-300` : `${className} transition-all duration-300 filter drop-shadow-xl`} ${loaded ? "opacity-100" : "opacity-0"}`}
        loading={priority ? "eager" : "lazy"}
        fetchPriority={priority ? "high" : "auto"}
        decoding="async"
      />
    </div>
  );
};

