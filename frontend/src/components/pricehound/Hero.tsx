"use client";

import React, { useRef } from "react";
import { motion, useScroll, useTransform } from "framer-motion";
import { HeroSpotlight } from "./HeroSpotlight";
import { ArbitrageStream } from "./ArbitrageStream";
import { EASE } from "./atoms";

const Line: React.FC<{ children: React.ReactNode; delay?: number }> = ({ children, delay = 0 }) => (
  <span className="block overflow-hidden pb-[0.05em]">
    <motion.span
      className="block"
      initial={{ y: "110%" }}
      animate={{ y: 0 }}
      transition={{ duration: 0.9, ease: EASE, delay }}
    >
      {children}
    </motion.span>
  </span>
);

export const Hero: React.FC<{
  onOpenTrackModal?: () => void;
}> = ({ onOpenTrackModal }) => {
  const ref = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const headY = useTransform(scrollYProgress, [0, 1], [0, -60]);
  const headOpacity = useTransform(scrollYProgress, [0, 0.6], [1, 0.3]);

  const todayStr = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });

  return (
    <section ref={ref} className="relative pt-8 sm:pt-12" data-testid="hero-section">
      <motion.div style={{ y: headY, opacity: headOpacity }} className="mx-auto max-w-[1440px] px-4 sm:px-6 lg:px-8">
        {/* Top Editorial Status Row */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2, duration: 0.8 }}
          className="mb-4 flex flex-wrap items-center justify-between gap-y-2 text-xs font-semibold uppercase tracking-[0.22em] text-slate-400"
        >
          <div className="flex items-center gap-2 text-emerald-400">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>
            <span>Live Pulse · 850 Stores Monitored</span>
          </div>
          <span className="text-slate-400 font-mono tracking-normal">{todayStr}</span>
        </motion.div>

        {/* Master Editorial Headline */}
        <div className="mb-8">
          <h1 className="text-5xl font-black tracking-[-0.04em] text-white sm:text-7xl lg:text-8xl">
            <Line delay={0.15}>
              <span>Drops of</span>
            </Line>
            <Line delay={0.25}>
              <span className="font-serif font-normal italic text-emerald-300">
                the Day
              </span>
            </Line>
          </h1>
        </div>

        {/* Asymmetrical 2-Column Grid */}
        <div className="grid gap-6 lg:grid-cols-12 items-stretch">
          {/* Hero Deal Spotlight (7 cols on lg) */}
          <div className="lg:col-span-7">
            <HeroSpotlight onOpenTrackModal={onOpenTrackModal} />
          </div>

          {/* Live Arbitrage Stream (5 cols on lg) */}
          <div className="lg:col-span-5">
            <ArbitrageStream onOpenTrackModal={onOpenTrackModal} />
          </div>
        </div>
      </motion.div>
    </section>
  );
};
