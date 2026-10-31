"use client";

import React from "react";
import { ExternalLink } from "lucide-react";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { markerHref, requestOwnerRead, detectExtension } from "@/lib/ownerBrowser";

interface OpenStoreButtonProps {
  listingId: number;
  url: string;
  storeName: string;
  /** true for a failed / blocked / unverified / unavailable / stale row: the PriceHound extension is asked to read the page in the owner's own browser. */
  readInBrowser: boolean;
  /** Called after a read was requested; `extension` is false when no extension answered (the page was opened normally). */
  onRequested?: (listingId: number, extension: boolean) => void;
  variant?: "button" | "link";
  className?: string;
  children?: React.ReactNode;
}

/**
 * The store link. It always opens the store page in a new tab. For a row that needs it, the address also carries the marker fragment
 * (#pricehound=<listing id>) and the dashboard bridge of the extension is told, so the extension reads that page in the owner's browser and sends the
 * reading to the local backend. Without the extension nothing changes except a one-line hint (reported through onRequested).
 */
export function OpenStoreButton({ listingId, url, storeName, readInBrowser, onRequested, variant = "button", className = "", children }: OpenStoreButtonProps) {
  const clean = cleanStoreUrl(url);
  if (!clean) return null;
  const href = readInBrowser ? markerHref(clean, listingId) : clean;
  const base =
    variant === "button"
      ? "inline-flex items-center justify-center gap-1.5 whitespace-nowrap shrink-0 min-h-10 px-4 rounded-full bg-white/5 hover:bg-white/10 text-zinc-300 hover:text-white border border-white/10 text-xs font-semibold transition-colors"
      : "text-accent underline inline-flex items-center py-3 md:py-0";
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      referrerPolicy="no-referrer"
      aria-label={readInBrowser ? `Open ${storeName} and read its price in your browser` : `Open ${storeName} store page`}
      title={readInBrowser ? "Opens the store and asks the PriceHound extension to read this page in your own browser" : undefined}
      onClick={(e) => {
        e.stopPropagation();
        if (!readInBrowser) return;
        // The tab opens through the normal link behaviour (no popup blocker); the request is only a hint for the extension.
        void requestOwnerRead(listingId).then(async (ack) => onRequested?.(listingId, ack || (await detectExtension())));
      }}
      className={`${base} ${className}`}
    >
      {children ?? (
        <>
          <span>{variant === "button" ? "Visit Store" : "Open store"}</span>
          {variant === "button" ? <ExternalLink className="w-3 h-3" aria-hidden="true" /> : null}
        </>
      )}
    </a>
  );
}
