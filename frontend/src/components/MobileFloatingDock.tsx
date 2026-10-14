"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import {
  Search,
  Bell,
  Plus,
  Flame,
  Store as StoreIcon,
  ShieldCheck,
  Command,
  Sliders,
  Layers,
  Heart,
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
    { href: "/deals", label: "Feed", icon: Flame },
    { href: "/alerts", label: "Alerts", icon: Bell },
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
    <nav aria-label="Quick navigation" className="md:hidden fixed bottom-4 inset-x-0 z-40 px-3 pointer-events-none flex items-center justify-center">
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
              aria-current={isActive ? "page" : undefined}
              className={`relative flex flex-col items-center justify-center px-2 py-1.5 rounded-full text-[11px] font-medium transition-colors select-none ${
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
              <Icon className={`w-4 h-4 mb-0.5 ${isActive ? themeConfig.accentText : "text-zinc-400"}`} aria-hidden="true" />
              <span>{link.label}</span>
            </Link>
          );
        })}

        {/* Spotlight Trigger */}
        <button
          type="button"
          aria-label="Search (Ctrl+K)"
          onClick={() => {
            playClickSound();
            onOpenSearch();
          }}
          title="Search (Ctrl+K)"
          className="flex flex-col items-center justify-center p-2 rounded-full text-zinc-400 hover:text-white transition-colors"
        >
          <Command className="w-4 h-4 text-zinc-300" aria-hidden="true" />
        </button>

        {/* Track button */}
        {onOpenTrackModal && (
          <button
            type="button"
            aria-label="Track a product"
            onClick={() => {
              playClickSound();
              onOpenTrackModal();
            }}
            title="Track a product"
            className={`w-8 h-8 rounded-full flex items-center justify-center ${themeConfig.buttonPrimary} shadow-md flex-shrink-0 ml-1`}
          >
            <Plus className="w-4 h-4 stroke-[3]" aria-hidden="true" />
          </button>
        )}
      </div>
    </nav>
  );
};
