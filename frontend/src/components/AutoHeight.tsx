"use client";

import React, { useLayoutEffect, useRef, useState } from "react";

/**
 * Wraps content that is swapped for other content of another height (tabs, panels): when `swapKey` changes the box eases from the old height to the new one,
 * so what is below it glides instead of jumping. Clipping is only on while the box is moving (a drop-down inside the content is never cut off at rest).
 * Use it together with `<AnimatePresence mode="popLayout">`, so the leaving content does not hold the old height.
 */
export function AutoHeight({ swapKey, children, className = "", duration = 320 }: { swapKey: string; children: React.ReactNode; className?: string; duration?: number }) {
  const outer = useRef<HTMLDivElement>(null);
  const lastHeight = useRef<number | null>(null);
  const lastKey = useRef(swapKey);
  const moving = useRef(false);
  const [style, setStyle] = useState<React.CSSProperties>({});

  useLayoutEffect(() => {
    const el = outer.current;
    if (!el) return undefined;
    let timer = 0;
    let raf = 0;
    if (lastKey.current !== swapKey && lastHeight.current !== null) {
      lastKey.current = swapKey;
      const from = lastHeight.current;
      moving.current = true;
      setStyle({ height: from, overflow: "hidden", transition: "none" });
      raf = window.requestAnimationFrame(() => {
        const incoming = el.lastElementChild as HTMLElement | null;      // the entering content is appended after the leaving one
        const to = incoming ? incoming.offsetHeight : el.scrollHeight;
        setStyle({ height: to, overflow: "hidden", transition: `height ${duration}ms cubic-bezier(0.32, 0.72, 0, 1)` });
        timer = window.setTimeout(() => {
          moving.current = false;
          setStyle({});
          lastHeight.current = el.offsetHeight;
        }, duration + 40);
      });
    }
    const ro = new ResizeObserver(() => {
      if (!moving.current) lastHeight.current = el.offsetHeight;
    });
    ro.observe(el);
    lastHeight.current = lastHeight.current ?? el.offsetHeight;
    return () => {
      ro.disconnect();
      window.cancelAnimationFrame(raf);
      window.clearTimeout(timer);
    };
  }, [swapKey, duration]);

  return (
    <div ref={outer} className={`relative ${className}`} style={style}>
      {children}
    </div>
  );
}
