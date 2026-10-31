"use client";

import React, { useEffect, useRef, useState } from "react";
import { animate } from "framer-motion";
import { useCurrency } from "@/context/CurrencyContext";

/**
 * A price that glides to its new value instead of jumping: the digits count from the old figure to the new one (about 0.7 s, easing out) and the text
 * flashes green when the price fell and red when it rose, but ONLY when the store's price really moved: switching the display currency rolls the digits to the
 * new amount with no colour (a different number in another currency is not a price change). `format` turns a number into the text shown.
 */
export function AnimatedPrice({ value, format, className = "" }: { value: number; format: (n: number) => string; className?: string }) {
  const [shown, setShown] = useState(value);
  const [tone, setTone] = useState<"down" | "up" | null>(null);
  const from = useRef(value);
  const { currency } = useCurrency();
  const lastCurrency = useRef(currency);
  useEffect(() => {
    if (from.current === value) {
      lastCurrency.current = currency;
      return undefined;
    }
    const switched = lastCurrency.current !== currency;
    lastCurrency.current = currency;
    setTone(switched || Math.abs(value - from.current) < Math.abs(from.current) * 0.0005 ? null : value < from.current ? "down" : "up");
    const controls = animate(from.current, value, {
      duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : switched ? 0.9 : 0.7,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (n) => setShown(n),
      onComplete: () => {
        from.current = value;
        setShown(value);
      },
    });
    const t = window.setTimeout(() => setTone(null), 2600);
    from.current = value;
    return () => {
      controls.stop();
      window.clearTimeout(t);
    };
  }, [value, currency]);
  return (
    <span
      className={`tabular-nums transition-colors duration-700 ${className}`}
      style={tone ? { color: tone === "down" ? "#10b981" : "#ef4444" } : undefined}
    >
      {format(shown)}
    </span>
  );
}
