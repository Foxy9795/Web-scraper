"use client";

import React, { useRef } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { TrendingDown, Bell, ArrowRight, ShieldCheck } from "lucide-react";
import { SavingsBadge } from "./atoms";
import { PriceChart } from "./PriceChart";
import { StoreChips, StoreOption } from "./StoreChips";
import { useCurrency } from "@/context/CurrencyContext";

const HERO_STORES: StoreOption[] = [
  { store: "amazon", name: "Amazon", price: 248 },
  { store: "bestbuy", name: "Best Buy", price: 279 },
  { store: "bh", name: "B&H Photo", price: 299 },
  { store: "target", name: "Target", price: 348 },
  { store: "walmart", name: "Walmart", price: 319 },
];

const HERO_HISTORY = [
  399, 399, 389, 380, 375, 360, 349, 349, 335, 320, 320, 310, 299, 290, 280, 275, 269, 259, 248
];

const TiltPod: React.FC<{
  image: string;
  title: string;
  discountPct: number;
}> = ({ image, title, discountPct }) => {
  const mx = useMotionValue(0);
  const my = useMotionValue(0);

  const rx = useSpring(useTransform(my, [-0.5, 0.5], [8, -8]), { stiffness: 150, damping: 20 });
  const ry = useSpring(useTransform(mx, [-0.5, 0.5], [-10, 10]), { stiffness: 150, damping: 20 });
  const ix = useSpring(useTransform(mx, [-0.5, 0.5], [-14, 14]), { stiffness: 120, damping: 22 });
  const iy = useSpring(useTransform(my, [-0.5, 0.5], [-10, 10]), { stiffness: 120, damping: 22 });

  const onMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    mx.set((e.clientX - r.left) / r.width - 0.5);
    my.set((e.clientY - r.top) / r.height - 0.5);
  };

  const reset = () => {
    mx.set(0);
    my.set(0);
  };

  return (
    <div
      style={{ perspective: 1200 }}
      onMouseMove={onMove}
      onMouseLeave={reset}
      className="relative"
    >
      <motion.div
        style={{ rotateX: rx, rotateY: ry, transformStyle: "preserve-3d" }}
        className="relative aspect-[4/3] sm:aspect-square overflow-hidden rounded-[28px] bg-white p-8 shadow-[0_30px_90px_-20px_rgba(0,0,0,0.85)]"
        data-testid="hero-product-pod"
      >
        {/* Soft emerald ambient under-glow */}
        <div className="absolute inset-x-12 bottom-6 h-12 rounded-[50%] bg-emerald-400/20 blur-2xl pointer-events-none" />

        {/* Product image with mix-blend-multiply on pure white container */}
        <motion.img
          src={image}
          alt={title}
          style={{ x: ix, y: iy, translateZ: 50 }}
          initial={{ scale: 1.15, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
          className="relative h-full w-full object-contain mix-blend-multiply filter drop-shadow-lg"
          onError={(e) => {
            // High-res fallback if local image is unavailable
            (e.target as HTMLImageElement).src =
              "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=800&q=80";
          }}
        />

        {/* 90-day low pill */}
        <div className="absolute left-4 top-4 flex items-center gap-1.5 rounded-full bg-[#0A0B0E]/90 backdrop-blur-md px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-white ring-1 ring-white/10">
          <TrendingDown className="h-3.5 w-3.5 text-emerald-400" />
          <span>90-Day Low</span>
        </div>

        {/* Local Extractive AI Badge */}
        <div className="absolute right-4 top-4 flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-1 text-[10px] font-semibold text-emerald-300 ring-1 ring-emerald-500/30">
          <ShieldCheck className="h-3 w-3" />
          <span>Schemer 211M Verified</span>
        </div>
      </motion.div>

      {/* Floating Tilted Savings Badge */}
      <div
        className="absolute -bottom-4 -right-2 sm:-right-4 z-20"
        style={{ transform: "rotate(-6deg)" }}
      >
        <SavingsBadge pct={discountPct} size="xl" testId="hero-discount-badge" />
      </div>
    </div>
  );
};

export const HeroSpotlight: React.FC<{
  onOpenTrackModal?: () => void;
}> = ({ onOpenTrackModal }) => {
  const { formatPrice } = useCurrency();

  return (
    <div
      className="relative overflow-hidden rounded-[32px] border border-white/10 bg-[#111217]/90 p-6 sm:p-8 lg:p-10 backdrop-blur-2xl shadow-[0_40px_100px_-30px_rgba(0,0,0,0.9)]"
      data-testid="hero-spotlight-card"
    >
      <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
        {/* Left Column: 3D Product Stage */}
        <div className="lg:col-span-6">
          <TiltPod
            image="https://pisces.bbystatic.com/image2/BestBuy_US/images/products/6554/6554160_sd.jpg"
            title="Sony WH-1000XM5 Wireless Noise Canceling Headphones"
            discountPct={42}
          />
        </div>

        {/* Right Column: Pricing Intelligence & Graph */}
        <div className="flex flex-col justify-between space-y-6 lg:col-span-6">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-ping" />
              <span>Deal Spotlight of the Day</span>
            </div>

            <h3 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Sony WH-1000XM5 ANC Headphones
            </h3>
            <p className="mt-1 text-sm text-slate-400 line-clamp-2">
              Industry-leading noise cancellation with auto personal optimizer, 30-hour battery life, and crystal-clear hands-free calling.
            </p>

            <div className="mt-4 flex items-baseline gap-3">
              <span className="text-3xl font-extrabold text-white tabular-nums sm:text-4xl">
                {formatPrice(248)}
              </span>
              <span className="text-lg text-slate-500 line-through tabular-nums">
                {formatPrice(399)}
              </span>
              <span className="rounded-full bg-emerald-500/15 px-2.5 py-1 text-xs font-bold text-emerald-400 ring-1 ring-emerald-500/30">
                Save {formatPrice(151)}
              </span>
            </div>
          </div>

          {/* Interactive Trajectory Graph */}
          <PriceChart data={HERO_HISTORY} />

          {/* Multi-Store Comparison Chips */}
          <StoreChips stores={HERO_STORES} />

          {/* CTA Track Alert Button */}
          <div className="pt-2">
            <button
              type="button"
              onClick={() => onOpenTrackModal?.()}
              className="flex w-full items-center justify-center gap-2 rounded-2xl bg-white px-6 py-3.5 text-sm font-bold text-black transition-all hover:bg-slate-100 hover:shadow-[0_10px_30px_rgba(255,255,255,0.2)] active:scale-[0.98]"
            >
              <Bell className="h-4 w-4" />
              <span>Set Instant Price Drop Alert</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
