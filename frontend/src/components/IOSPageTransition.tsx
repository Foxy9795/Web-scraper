"use client";

import React, { createContext, useContext } from "react";
import { usePathname } from "next/navigation";
import { motion, Transition } from "framer-motion";
import { useSettings } from "@/context/SettingsContext";

// app/template.tsx already wraps every page in this transition; a page that wraps itself again would fade and slide twice. The inner one passes through.
const InsideTransition = createContext(false);

interface IOSPageTransitionProps {
  children: React.ReactNode;
}

export const IOSPageTransition: React.FC<IOSPageTransitionProps> = ({ children }) => {
  const { animationStyle, themeConfig } = useSettings();
  const nested = useContext(InsideTransition);
  const pathname = usePathname();

  const getTransitionConfig = (): {
    initial: any;
    animate: any;
    transition: Transition;
  } => {
    if (animationStyle === "playful") {
      return {
        initial: { opacity: 0.88, y: 8, scale: 0.99 },
        animate: { opacity: 1, y: 0, scale: 1 },
        transition: {
          type: "spring",
          stiffness: themeConfig.springConfig.stiffness,
          damping: themeConfig.springConfig.damping,
          mass: themeConfig.springConfig.mass,
        },
      };
    }

    if (animationStyle === "reduced") {
      return {
        initial: { opacity: 1 },
        animate: { opacity: 1 },
        transition: { duration: 0.05 },
      };
    }

    // Default Apple "silky"
    return {
      initial: { opacity: 0, scale: 0.985, y: 8 },
      animate: { opacity: 1, scale: 1, y: 0 },
      transition: {
        duration: 0.35,
        ease: [0.16, 1, 0.3, 1], // Apple fluid ease
      },
    };
  };

  const config = getTransitionConfig();

  // A product page opens with the card picture morphing into its hero picture: the page itself must not also fade and slide
  // Coming back from a product: its picture has just shrunk into its card, so the catalog must not fade in over it
  const [skipEntrance] = React.useState(() => {
    if (typeof window === "undefined" || pathname !== "/") return false;
    try {
      const flag = window.sessionStorage.getItem("pricehound_skip_entrance");
      if (flag) window.sessionStorage.removeItem("pricehound_skip_entrance");
      return !!flag;
    } catch {
      return false;
    }
  });

  // `will-change: transform` makes an element the containing block of every `position: fixed` pop-up inside the page (the overlay then spans the whole page height and the
  // dialog sits far below the screen). It is only wanted while the entrance runs, so it is dropped once the animation has finished.
  const [settled, setSettled] = React.useState(false);

  if (nested || pathname.startsWith("/products/") || skipEntrance) return <>{children}</>;

  return (
    <InsideTransition.Provider value={true}>
      <motion.div
        initial={config.initial}
        animate={config.animate}
        transition={config.transition}
        onAnimationComplete={() => setSettled(true)}
        className="w-full flex-1 flex flex-col"
        style={{
          transformOrigin: "50% 0%",
          willChange: settled ? "auto" : "transform, opacity",
        }}
      >
        {children}
      </motion.div>
    </InsideTransition.Provider>
  );
};
