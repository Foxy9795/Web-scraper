"use client";

import React from "react";
import { motion, Transition } from "framer-motion";
import { useSettings } from "@/context/SettingsContext";

interface IOSPageTransitionProps {
  children: React.ReactNode;
}

export const IOSPageTransition: React.FC<IOSPageTransitionProps> = ({ children }) => {
  const { animationStyle, themeConfig } = useSettings();

  const getTransitionConfig = (): {
    initial: any;
    animate: any;
    transition: Transition;
  } => {
    if (animationStyle === "playful") {
      return {
        initial: { opacity: 0.88, y: 10, scale: 0.99 },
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

    // Default "silky"
    return {
      initial: { opacity: 0.92, y: 6, scale: 0.995 },
      animate: { opacity: 1, y: 0, scale: 1 },
      transition: {
        duration: 0.22,
        ease: [0.16, 1, 0.3, 1], // Apple fluid ease
      },
    };
  };

  const config = getTransitionConfig();

  return (
    <motion.div
      initial={config.initial}
      animate={config.animate}
      transition={config.transition}
      className="w-full flex-1 flex flex-col"
    >
      {children}
    </motion.div>
  );
};
