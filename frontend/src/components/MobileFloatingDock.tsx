"use client";

import React from "react";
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

  const links = [
    { href: "/", label: "Catalog", icon: Search },
    { href: "/groups", label: "Bundles", icon: Layers },
    { href: "/deals", label: "Deals", icon: Flame },
    { href: "/stores", label: "Stores", icon: StoreIcon },
    { href: "/audit", label: "Audit", icon: ShieldCheck },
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
    <div className="md:hidden fixed bottom-4 inset-x-0 z-40 px-4 pointer-events-none flex items-center justify-center">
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
              className={`relative flex flex-col items-center justify-center px-3 py-1.5 rounded-full text-[10px] font-medium transition-colors select-none ${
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
          className="flex flex-col items-center justify-center p-2 rounded-full text-zinc-400 hover:text-white transition-colors"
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
