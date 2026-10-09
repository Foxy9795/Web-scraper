"use client";

import React, { useState } from "react";
import { Store } from "lucide-react";
import { getStoreFaviconUrl } from "../lib/imageResolver";

interface StoreLogoProps {
  domain: string;
  name?: string;
  className?: string;
  size?: number;
}

export const StoreLogo: React.FC<StoreLogoProps> = ({
  domain,
  name,
  className = "w-6 h-6 rounded-lg",
  size = 24,
}) => {
  const faviconUrl = getStoreFaviconUrl(domain);
  const [hasError, setHasError] = useState(false);

  if (!faviconUrl || hasError) {
    return (
      <div
        className={`relative inline-flex items-center justify-center bg-zinc-950 border border-zinc-800 rounded-lg text-zinc-400 flex-shrink-0 ${className}`}
        style={{ width: size, height: size }}
      >
        <Store className="w-3.5 h-3.5 text-zinc-400" />
      </div>
    );
  }

  return (
    <div
      className={`relative inline-flex items-center justify-center overflow-hidden bg-zinc-950 border border-zinc-800 rounded-lg shadow-sm flex-shrink-0 ${className}`}
      style={{ width: size, height: size }}
    >
      <img
        src={faviconUrl}
        alt={name || domain}
        onError={() => setHasError(true)}
        className="w-full h-full object-contain p-0.5"
        loading="lazy"
      />
    </div>
  );
};
