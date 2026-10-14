"use client";

import React, { useState, useEffect } from "react";
import { Navbar } from "./Navbar";
import { Sidebar } from "./Sidebar";
import { CommandPalette } from "./CommandPalette";
import { AppleToast } from "./AppleToast";
import { MobileFloatingDock } from "./MobileFloatingDock";
import { ProductQuickViewModal } from "./ProductQuickViewModal";
import { TrackProductModal } from "./TrackProductModal";
import { MotionConfig } from "framer-motion";
import { useSettings } from "@/context/SettingsContext";

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { navLayout, playClickSound, animationStyle } = useSettings();

  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isTrackOpen, setIsTrackOpen] = useState(false);
  const [quickViewProductId, setQuickViewProductId] = useState<number | null>(null);

  // Global Keyboard Shortcuts (Cmd+K / Ctrl+K)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        playClickSound();
        setIsSearchOpen((prev) => !prev);
      }
    };

    const handleOpenCommandPalette = () => {
      setIsSearchOpen(true);
    };

    const handleOpenQuickView = (e: Event) => {
      const customEvent = e as CustomEvent<{ productId: number }>;
      if (customEvent.detail && customEvent.detail.productId) {
        setQuickViewProductId(customEvent.detail.productId);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("open-command-palette", handleOpenCommandPalette);
    window.addEventListener("open-quick-view", handleOpenQuickView);

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("open-command-palette", handleOpenCommandPalette);
      window.removeEventListener("open-quick-view", handleOpenQuickView);
    };
  }, [playClickSound]);

  return (
    <MotionConfig reducedMotion={animationStyle === "reduced" ? "always" : "user"}>
      <a href="#main-content" className="skip-link">Skip to content</a>
      {navLayout === "sidebar" ? (
        <div className="min-h-screen flex w-full bg-transparent text-foreground">
          <Sidebar
            onOpenSearch={() => setIsSearchOpen(true)}
            onOpenTrackModal={() => setIsTrackOpen(true)}
          />
          <div className="flex-1 flex flex-col min-w-0 pb-20 md:pb-8">
            <div id="main-content" tabIndex={-1} className="p-4 sm:p-6 lg:p-8 flex-1 outline-none">
              {children}
            </div>
          </div>
        </div>
      ) : (
        <div className="min-h-screen flex flex-col w-full bg-transparent text-foreground pb-20 md:pb-8">
          <Navbar
            onOpenSearch={() => setIsSearchOpen(true)}
          />
          <div id="main-content" tabIndex={-1} className="flex-1 flex flex-col outline-none">
            {children}
          </div>
        </div>
      )}

      {/* Global Spotlight Command Palette (Cmd+K) */}
      <CommandPalette
        isOpen={isSearchOpen}
        onClose={() => setIsSearchOpen(false)}
        onOpenTrackModal={() => {
          setIsSearchOpen(false);
          setIsTrackOpen(true);
        }}
      />

      {/* Global Dynamic Island Apple Toast Feedback */}
      <AppleToast />

      {/* Global Mobile Ergonomic Floating Dock */}
      <MobileFloatingDock
        onOpenSearch={() => setIsSearchOpen(true)}
        onOpenTrackModal={() => setIsTrackOpen(true)}
      />

      {/* Global Quick Glance Modal */}
      <ProductQuickViewModal
        productId={quickViewProductId}
        onClose={() => setQuickViewProductId(null)}
      />

      {/* Global Track Product Modal */}
      <TrackProductModal
        isOpen={isTrackOpen}
        onClose={() => setIsTrackOpen(false)}
      />
    </MotionConfig>
  );
};

