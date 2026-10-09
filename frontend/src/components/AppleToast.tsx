"use client";

import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { CheckCircle2, AlertCircle, Info, Sparkles, X } from "lucide-react";
import { useSettings } from "@/context/SettingsContext";

export interface ToastEventDetail {
  message: string;
  subtitle?: string;
  type?: "success" | "info" | "warning" | "error";
  duration?: number;
}

export function showAppleToast(detail: ToastEventDetail) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("apple-toast-notify", { detail }));
  }
}

export const AppleToast: React.FC = () => {
  const { themeConfig, animationStyle } = useSettings();
  const [toast, setToast] = useState<(ToastEventDetail & { id: number }) | null>(null);

  useEffect(() => {
    const handleToast = (e: Event) => {
      const customEvent = e as CustomEvent<ToastEventDetail>;
      if (!customEvent.detail) return;

      const newToast = {
        ...customEvent.detail,
        id: Date.now(),
      };
      setToast(newToast);

      const duration = customEvent.detail.duration || 3200;
      setTimeout(() => {
        setToast((current) => (current?.id === newToast.id ? null : current));
      }, duration);
    };

    window.addEventListener("apple-toast-notify", handleToast);
    return () => window.removeEventListener("apple-toast-notify", handleToast);
  }, []);

  if (!toast) return null;

  const getIcon = () => {
    if (toast.type === "error") return AlertCircle;
    if (toast.type === "warning") return AlertCircle;
    if (toast.type === "info") return Info;
    return CheckCircle2;
  };

  const Icon = getIcon();

  const getColorStyles = () => {
    if (toast.type === "error") {
      return {
        border: "border-rose-500/30",
        bg: "bg-rose-500/15",
        text: "text-rose-400",
        iconBg: "bg-rose-500/20 text-rose-300",
      };
    }
    if (toast.type === "warning") {
      return {
        border: "border-amber-500/30",
        bg: "bg-amber-500/15",
        text: "text-amber-400",
        iconBg: "bg-amber-500/20 text-amber-300",
      };
    }
    if (toast.type === "info") {
      return {
        border: "border-sky-500/30",
        bg: "bg-sky-500/15",
        text: "text-sky-400",
        iconBg: "bg-sky-500/20 text-sky-300",
      };
    }
    return {
      border: themeConfig.accentBorder,
      bg: themeConfig.accentBg,
      text: themeConfig.accentText,
      iconBg: `${themeConfig.pillActiveBg}`,
    };
  };

  const colors = getColorStyles();

  return (
    <div className="fixed top-5 left-1/2 -translate-x-1/2 z-[100] pointer-events-none flex flex-col items-center">
      <AnimatePresence>
        <motion.div
          key={toast.id}
          initial={{ opacity: 0, y: -20, scale: 0.92 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -16, scale: 0.92 }}
          transition={{
            type: "spring",
            stiffness: animationStyle === "playful" ? 450 : 380,
            damping: animationStyle === "playful" ? 20 : 26,
          }}
          className={`pointer-events-auto apple-glass rounded-full px-4 py-2.5 shadow-2xl border ${colors.border} flex items-center gap-3 max-w-md w-auto select-none`}
        >
          <div className={`w-7 h-7 rounded-full flex items-center justify-center flex-shrink-0 ${colors.iconBg}`}>
            <Icon className="w-4 h-4 stroke-[2.5]" />
          </div>

          <div className="flex flex-col min-w-0 pr-1">
            <span className="text-xs font-bold text-white tracking-tight truncate">
              {toast.message}
            </span>
            {toast.subtitle && (
              <span className="text-[11px] text-zinc-400 truncate leading-tight">
                {toast.subtitle}
              </span>
            )}
          </div>

          <button
            onClick={() => setToast(null)}
            className="p-1 rounded-full text-zinc-400 hover:text-white transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </motion.div>
      </AnimatePresence>
    </div>
  );
};
