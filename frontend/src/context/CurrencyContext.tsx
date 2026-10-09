"use client";

import React, { createContext, useContext, useState, useEffect } from "react";

export interface CurrencyInfo {
  code: string;
  symbol: string;
  label: string;
  name: string;
}

export const SUPPORTED_CURRENCIES: CurrencyInfo[] = [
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

export const EXCHANGE_RATES: Record<string, number> = {
  USD: 1.0,
  INR: 86.85,
  EUR: 0.925,
  GBP: 0.789,
  CAD: 1.378,
  AUD: 1.542,
  JPY: 154.6,
  SGD: 1.348,
  AED: 3.673,
  CNY: 7.255,
  CHF: 0.884,
  NZD: 1.662,
  HKD: 7.785,
  SEK: 10.68,
  KRW: 1395.0,
  BRL: 5.58,
  MXN: 18.45,
  ZAR: 18.25,
  SAR: 3.751,
  THB: 36.8,
  TRY: 34.2,
  TWD: 32.4,
  PLN: 3.98,
  NOK: 10.85,
  DKK: 6.9,
  HUF: 368.5,
  CZK: 23.4,
  ILS: 3.72,
  PHP: 58.6,
  MYR: 4.42,
  IDR: 16250.0,
  VND: 25400.0,
  EGP: 48.6,
  PKR: 278.5,
  BDT: 119.8,
  NGN: 1560.0,
};

interface CurrencyContextType {
  currency: string;
  setCurrency: (currency: string) => void;
  currencySymbol: string;
  convertPrice: (amount?: number | null, fromCurrency?: string, toCurrency?: string) => number;
  formatPrice: (amount?: number | null, fromCurrency?: string, toCurrency?: string) => string;
}

const CurrencyContext = createContext<CurrencyContextType>({
  currency: "USD",
  setCurrency: () => {},
  currencySymbol: "$",
  convertPrice: () => 0,
  formatPrice: () => "$0.00",
});

export const getCurrencySymbol = (c: string): string => {
  const found = SUPPORTED_CURRENCIES.find((item) => item.code === (c || "").toUpperCase());
  return found ? found.symbol : "$";
};

export const CurrencyProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [currency, setCurrencyState] = useState<string>("USD");
  // Children's effects run before this one. Without the gate every page fetched its data in USD first and, depending on which reply
  // arrived last, could show USD figures after the saved currency had loaded.
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Read persisted currency preference from localStorage on mount
    try {
      const saved = localStorage.getItem("pricehound_currency");
      if (saved && SUPPORTED_CURRENCIES.some((c) => c.code === saved)) {
        setCurrencyState(saved);
      }
    } catch (e) {
      console.warn("Could not read currency from localStorage", e);
    }
    setReady(true);
  }, []);

  const setCurrency = (newCurrency: string) => {
    setCurrencyState(newCurrency);
    try {
      localStorage.setItem("pricehound_currency", newCurrency);
    } catch (e) {
      console.warn("Could not save currency to localStorage", e);
    }
  };

  const convertPrice = (amount?: number | null, fromCurrency?: string, toCurrency?: string): number => {
    if (amount === undefined || amount === null || isNaN(amount) || amount <= 0) {
      return 0;
    }
    const fromCurr = (fromCurrency || "USD").toUpperCase().trim();
    const toCurr = (toCurrency || currency).toUpperCase().trim();

    if (fromCurr === toCurr) {
      return amount;
    }

    const fromRate = EXCHANGE_RATES[fromCurr];
    const toRate = EXCHANGE_RATES[toCurr];

    if (!fromRate) {
      console.warn(`[CurrencyWarning] Unrecognized source currency code: '${fromCurr}'. Defaulting to 1.0.`);
    }
    if (!toRate) {
      console.warn(`[CurrencyWarning] Unrecognized target currency code: '${toCurr}'. Defaulting to 1.0.`);
    }

    const effectiveFrom = fromRate || 1.0;
    const effectiveTo = toRate || 1.0;

    const usdAmount = amount / effectiveFrom;
    return usdAmount * effectiveTo;
  };

  const formatPrice = (amount?: number | null, fromCurrency?: string, toCurrency?: string): string => {
    const converted = convertPrice(amount, fromCurrency, toCurrency);
    const targetCurr = (toCurrency || currency).toUpperCase().trim();
    const symbol = getCurrencySymbol(targetCurr);
    return `${symbol}${converted.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  if (!ready) return null;

  return (
    <CurrencyContext.Provider
      value={{
        currency,
        setCurrency,
        currencySymbol: getCurrencySymbol(currency),
        convertPrice,
        formatPrice,
      }}
    >
      {children}
    </CurrencyContext.Provider>
  );
};

export const useCurrency = () => useContext(CurrencyContext);
