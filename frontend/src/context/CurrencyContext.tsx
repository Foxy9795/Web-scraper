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

interface CurrencyContextType {
  currency: string;
  setCurrency: (currency: string) => void;
  currencySymbol: string;
}

const CurrencyContext = createContext<CurrencyContextType>({
  currency: "USD",
  setCurrency: () => {},
  currencySymbol: "$",
});

const getCurrencySymbol = (c: string): string => {
  const found = SUPPORTED_CURRENCIES.find((item) => item.code === c);
  return found ? found.symbol : "$";
};

export const CurrencyProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [currency, setCurrencyState] = useState<string>("USD");

  useEffect(() => {
    // Read persisted currency preference from localStorage on mount
    try {
      const saved = localStorage.getItem("pricehound_currency");
      if (saved) {
        setCurrencyState(saved);
      }
    } catch (e) {
      console.warn("Could not read currency from localStorage", e);
    }
  }, []);

  const setCurrency = (newCurrency: string) => {
    setCurrencyState(newCurrency);
    try {
      localStorage.setItem("pricehound_currency", newCurrency);
    } catch (e) {
      console.warn("Could not save currency to localStorage", e);
    }
  };

  return (
    <CurrencyContext.Provider
      value={{
        currency,
        setCurrency,
        currencySymbol: getCurrencySymbol(currency),
      }}
    >
      {children}
    </CurrencyContext.Provider>
  );
};

export const useCurrency = () => useContext(CurrencyContext);
