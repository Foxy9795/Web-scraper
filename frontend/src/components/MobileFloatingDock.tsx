"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import {
  Search,
  Plus,
  Flame,
  Store as StoreIcon,
  ShieldCheck,
  Command,
  Sliders,
  Layers,
  Heart,
  Sparkles,
  Globe,
} from "lucide-react";
import { useSettings } from "@/context/SettingsContext";

interface MobileFloatingDockProps {
  onOpenSearch: () => void;
  onOpenTrackModal?: () => void;
}

export const MobileFloatingDock: React.FC<MobileFloatingDockProps> = ({
  onOpenSearch,
  onOpenTrackModal,
}) => {
  const pathname = usePathname();
  const { themeConfig, animationStyle, playClickSound } = useSettings();
  const [hidden, setHidden] = useState(false);
  const lastY = useRef(0);
  useEffect(() => {
    const onScroll = () => {
      const y = window.scrollY;
      if (Math.abs(y - lastY.current) < 12) return;
      setHidden(y > lastY.current && y > 120);      // down: out of the way; up (or at the top): back
      lastY.current = y;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const links = [
    { href: "/", label: "Catalog", icon: Search },
    { href: "/new-arrivals", label: "New", icon: Sparkles },
    { href: "/search", label: "Search", icon: Globe },
    { href: "/settings", label: "Settings", icon: Sliders },
  ];

  const springTransition =
    animationStyle === "playful"
      ? {
          type: "spring" as const,
          stiffness: themeConfig.springConfig.stiffness,
          damping: themeConfig.springConfig.damping,
          mass: themeConfig.springConfig.mass,
        }
      : animationStyle === "silky"
      ? { duration: 0.2, ease: [0.16, 1, 0.3, 1] as [number, number, number, number] }
      : { duration: 0.05 };

  return (
    <div className={`md:hidden fixed bottom-4 inset-x-0 z-40 px-4 pointer-events-none flex items-center justify-center transition-transform duration-200 ${hidden ? "translate-y-28" : "translate-y-0"}`}>
      <div className="pointer-events-auto apple-glass rounded-full px-3 py-2 shadow-2xl border border-white/15 flex items-center justify-between gap-1 max-w-sm w-full">
        {/* Navigation links */}
        {links.map((link) => {
          const Icon = link.icon;
          const isActive = pathname === link.href;

          return (
            <Link
              key={link.href}
              href={link.href}
              onClick={() => playClickSound()}
              className={`relative flex flex-col items-center justify-center px-3 py-1.5 rounded-full text-[11px] font-medium transition-colors select-none ${
                isActive ? "text-white font-bold" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {isActive && (
                <motion.div
                  layoutId="active-mobile-dock-pill"
                  className="absolute inset-0 rounded-full apple-glass-pill-active -z-10 shadow-sm"
                  style={{ borderColor: `${themeConfig.primaryColor}40` }}
                  transition={springTransition}
                />
              )}
              <Icon className={`w-4 h-4 mb-0.5 ${isActive ? themeConfig.accentText : "text-zinc-400"}`} />
              <span>{link.label}</span>
            </Link>
          );
        })}

        {/* Spotlight Trigger */}
        <button
          type="button"
          aria-label="Open Spotlight Search (Cmd+K)"
          onClick={() => {
            playClickSound();
            onOpenSearch();
          }}
          title="Open Spotlight Search (Cmd+K)"
          className="hidden"
        >
          <Command className="w-4 h-4 text-zinc-300" />
        </button>

        {/* Track button */}
        {onOpenTrackModal && (
          <button
            type="button"
            aria-label="Track a new product URL"
            onClick={() => {
              playClickSound();
              onOpenTrackModal();
            }}
            title="Track Any Store URL"
            className={`w-8 h-8 rounded-full flex items-center justify-center ${themeConfig.buttonPrimary} shadow-md flex-shrink-0 ml-1`}
          >
            <Plus className="w-4 h-4 stroke-[3]" />
          </button>
        )}
      </div>
    </div>
  );
};
