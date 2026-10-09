"use client";

import React, { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronDown, Check } from "lucide-react";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

export const SUPPORTED_CURRENCIES = [
  { code: "USD", symbol: "$", label: "USD ($)", name: "US Dollar" },
  { code: "INR", symbol: "₹", label: "INR (₹)", name: "Indian Rupee" },
  { code: "EUR", symbol: "€", label: "EUR (€)", name: "Euro" },
  { code: "GBP", symbol: "£", label: "GBP (£)", name: "British Pound" },
  { code: "CAD", symbol: "CA$", label: "CAD (CA$)", name: "Canadian Dollar" },
  { code: "AUD", symbol: "A$", label: "AUD (A$)", name: "Australian Dollar" },
  { code: "JPY", symbol: "¥", label: "JPY (¥)", name: "Japanese Yen" },
  { code: "SGD", symbol: "S$", label: "SGD (S$)", name: "Singapore Dollar" },
  { code: "AED", symbol: "AED", label: "AED (د.إ)", name: "UAE Dirham" },
];

interface CurrencySelectorProps {
  currentCurrency?: string;
  onCurrencyChange?: (currency: string) => void;
}

export const CurrencySelector: React.FC<CurrencySelectorProps> = ({
  currentCurrency,
  onCurrencyChange,
}) => {
  const { currency: contextCurrency, setCurrency: setContextCurrency } = useCurrency();
  const { animationStyle } = useSettings();
  const activeCurrency = currentCurrency || contextCurrency;
  const handleChange = onCurrencyChange || setContextCurrency;

  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const selectedItem =
    SUPPORTED_CURRENCIES.find((c) => c.code === activeCurrency) ||
    SUPPORTED_CURRENCIES[0];

  // Close on outside click
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsOpen(false);
      }
    };

    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
      document.addEventListener("keydown", handleKeyDown);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const selectCurrency = (code: string) => {
    handleChange(code);
    setIsOpen(false);
  };

  return (
    <div className="relative inline-flex items-center" ref={dropdownRef}>
      {/* Apple Glass Pill Trigger */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={`apple-button apple-glass-pill flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all ${
          isOpen
            ? "apple-glass-pill-active text-white border-emerald-500/40 shadow-lg shadow-emerald-500/10"
            : "text-zinc-200 hover:text-white"
        }`}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
      >
        <span className="font-mono text-emerald-400">{selectedItem.symbol}</span>
        <span>{selectedItem.code}</span>
        <ChevronDown
          className={`w-3 h-3 text-zinc-400 transition-transform duration-300 ease-out ${
            isOpen ? "rotate-180 text-emerald-400" : ""
          }`}
        />
      </button>

      {/* Apple Frosted Glass Dropdown Menu */}
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, scale: 0.92, y: 6 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.94, y: 4 }}
            transition={{
              type: "spring",
              stiffness: animationStyle === "playful" ? 450 : 360,
              damping: animationStyle === "playful" ? 22 : 28,
              mass: 0.6,
            }}
            className="absolute top-full right-0 mt-2 w-52 rounded-2xl apple-glass p-1.5 shadow-2xl border border-white/10 z-50 overflow-hidden backdrop-blur-2xl"
            role="listbox"
          >
            <div className="px-2.5 py-1.5 mb-1 border-b border-white/5 flex items-center justify-between">
              <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                Display Currency
              </span>
              <span className="text-[9px] font-mono px-1.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                Live FX
              </span>
            </div>

            <div className="space-y-0.5 max-h-64 overflow-y-auto pr-0.5">
              {SUPPORTED_CURRENCIES.map((c) => {
                const isSelected = c.code === activeCurrency;
                return (
                  <button
                    key={c.code}
                    type="button"
                    onClick={() => selectCurrency(c.code)}
                    role="option"
                    aria-selected={isSelected}
                    className={`w-full text-left px-2.5 py-2 rounded-xl text-xs flex items-center justify-between transition-all group ${
                      isSelected
                        ? "bg-emerald-500/20 text-emerald-300 font-semibold shadow-sm"
                        : "text-zinc-300 hover:bg-white/[0.08] hover:text-white"
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <div
                        className={`w-6 h-6 rounded-lg flex items-center justify-center font-mono text-[11px] font-bold ${
                          isSelected
                            ? "bg-emerald-500 text-black shadow-sm"
                            : "bg-white/5 text-zinc-400 group-hover:text-white group-hover:bg-white/10"
                        }`}
                      >
                        {c.symbol}
                      </div>
                      <div>
                        <div className="text-xs font-semibold text-white group-hover:text-emerald-300 transition-colors">
                          {c.code}
                        </div>
                        <div className="text-[10px] text-zinc-400 leading-tight">
                          {c.name}
                        </div>
                      </div>
                    </div>

                    {isSelected && (
                      <div className="w-4 h-4 rounded-full bg-emerald-500 text-black flex items-center justify-center flex-shrink-0">
                        <Check className="w-2.5 h-2.5 stroke-[3]" />
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
