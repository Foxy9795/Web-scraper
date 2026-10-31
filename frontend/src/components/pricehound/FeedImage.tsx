"use client";

import React, { useEffect, useRef, useState } from "react";
import { getOptimizedImageUrl } from "@/lib/api";

/**
 * A feed picture that does not give up on the first failure: the proxied picture is tried, then once more after a pause (the proxy can be busy while
 * many cards load), then the store's own address directly, and only then a neutral tile with the store's initial. Loaded lazily.
 */
export function FeedImage({ url, width = 360, className = "h-full w-full object-contain" }: { url: string; width?: number; initial?: string; className?: string }) {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const img = useRef<HTMLImageElement>(null);
  useEffect(() => {
    setAttempt(0);
    setLoaded(false);
  }, [url]);
  // A picture that is already in the browser cache can finish loading before React attaches onLoad, and would then stay invisible: look at it once mounted.
  useEffect(() => {
    const el = img.current;
    if (el && el.complete && el.naturalWidth > 0) setLoaded(true);
    else if (el && el.complete && el.naturalWidth === 0 && attempt < 3 && !el.currentSrc) setAttempt((a) => a + 1);
  }, [attempt, url]);
  // a request that hangs (cold proxy, slow store) must not leave the card blank: move on to the next attempt after a while
  useEffect(() => {
    if (loaded || attempt >= 3) return;
    const t = window.setTimeout(() => setAttempt((a) => a + 1), attempt === 0 ? 20000 : 12000);
    return () => window.clearTimeout(t);
  }, [attempt, loaded, url]);
  if (attempt >= 3) {
    return <span className="block h-full w-full rounded-lg bg-black/[0.05]" aria-hidden="true" />;      // no letter: a plain tile when every attempt failed
  }
  const src = attempt === 2 ? url : `${getOptimizedImageUrl(url, false, width)}${attempt === 1 ? "&r=1" : ""}`;
  return (
    <span className="relative block h-full w-full">
    {!loaded && <span className="absolute inset-0 animate-pulse rounded-lg bg-black/[0.05]" aria-hidden="true" />}
    <img
      ref={img}
      key={attempt}
      src={src}
      alt=""
      decoding="async"
      referrerPolicy="no-referrer"
      className={`${className} transition-opacity duration-500 ${loaded ? "opacity-100" : "opacity-0"}`}
      onLoad={() => setLoaded(true)}
      onError={() => {
        if (attempt === 0) window.setTimeout(() => setAttempt(1), 1500);
        else setAttempt((a) => a + 1);
      }}
    />
    </span>
  );
}
