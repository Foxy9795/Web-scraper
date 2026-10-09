"use client";

import React, { useState } from "react";
import { Package } from "lucide-react";
import { getOptimizedImageUrl } from "../lib/api";

interface ProductImageProps {
  src?: string;
  alt: string;
  title?: string;
  category?: string;
  className?: string;
  containerClassName?: string;
  priority?: boolean;
  transparent?: boolean;
}

export const ProductImage: React.FC<ProductImageProps> = ({
  src,
  alt,
  title,
  category,
  className = "max-h-full max-w-full object-contain",
  containerClassName = "w-full h-full flex items-center justify-center p-3 relative",
  transparent = false,
}) => {
  const [hasError, setHasError] = useState(false);
  const [triedFallback, setTriedFallback] = useState(false);

  if (!src || src.trim().length === 0 || hasError) {
    return (
      <div className={containerClassName}>
        <div className="flex flex-col items-center justify-center gap-2 text-zinc-500">
          <Package className="w-10 h-10 stroke-[1.5] opacity-60" />
          <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            {category || "Product"}
          </span>
        </div>
      </div>
    );
  }

  const imageUrl = triedFallback ? src : getOptimizedImageUrl(src, transparent);

  return (
    <div className={containerClassName}>
      <img
        src={imageUrl}
        alt={alt || title || "Product image"}
        onError={() => {
          if (!triedFallback && src) {
            setTriedFallback(true);
          } else {
            setHasError(true);
          }
        }}
        className={`${className} transition-all duration-300 filter drop-shadow-xl`}
        loading="lazy"
        decoding="async"
      />
    </div>
  );
};

