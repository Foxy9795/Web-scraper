"use client";

import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from "react";
import { API_BASE } from "@/lib/api";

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
  { code: "CNY", symbol: "¥", label: "CNY (¥)", name: "Chinese Yuan" },
  { code: "CHF", symbol: "CHF ", label: "CHF (CHF)", name: "Swiss Franc" },
  { code: "NZD", symbol: "NZ$", label: "NZD (NZ$)", name: "New Zealand Dollar" },
  { code: "HKD", symbol: "HK$", label: "HKD (HK$)", name: "Hong Kong Dollar" },
  { code: "KRW", symbol: "₩", label: "KRW (₩)", name: "South Korean Won" },
  { code: "SEK", symbol: "kr", label: "SEK (kr)", name: "Swedish Krona" },
  { code: "NOK", symbol: "kr", label: "NOK (kr)", name: "Norwegian Krone" },
  { code: "DKK", symbol: "kr", label: "DKK (kr)", name: "Danish Krone" },
  { code: "PLN", symbol: "zł", label: "PLN (zł)", name: "Polish Zloty" },
  { code: "CZK", symbol: "Kč", label: "CZK (Kč)", name: "Czech Koruna" },
  { code: "HUF", symbol: "Ft", label: "HUF (Ft)", name: "Hungarian Forint" },
  { code: "RON", symbol: "lei", label: "RON (lei)", name: "Romanian Leu" },
  { code: "TRY", symbol: "₺", label: "TRY (₺)", name: "Turkish Lira" },
  { code: "ILS", symbol: "₪", label: "ILS (₪)", name: "Israeli Shekel" },
  { code: "SAR", symbol: "SR ", label: "SAR (SR)", name: "Saudi Riyal" },
  { code: "QAR", symbol: "QR ", label: "QAR (QR)", name: "Qatari Riyal" },
  { code: "KWD", symbol: "KD ", label: "KWD (KD)", name: "Kuwaiti Dinar" },
  { code: "EGP", symbol: "E£", label: "EGP (E£)", name: "Egyptian Pound" },
  { code: "ZAR", symbol: "R", label: "ZAR (R)", name: "South African Rand" },
  { code: "NGN", symbol: "₦", label: "NGN (₦)", name: "Nigerian Naira" },
  { code: "BRL", symbol: "R$", label: "BRL (R$)", name: "Brazilian Real" },
  { code: "MXN", symbol: "Mex$", label: "MXN (Mex$)", name: "Mexican Peso" },
  { code: "ARS", symbol: "AR$", label: "ARS (AR$)", name: "Argentine Peso" },
  { code: "CLP", symbol: "CLP ", label: "CLP (CLP)", name: "Chilean Peso" },
  { code: "COP", symbol: "COP ", label: "COP (COP)", name: "Colombian Peso" },
  { code: "THB", symbol: "฿", label: "THB (฿)", name: "Thai Baht" },
  { code: "MYR", symbol: "RM", label: "MYR (RM)", name: "Malaysian Ringgit" },
  { code: "IDR", symbol: "Rp", label: "IDR (Rp)", name: "Indonesian Rupiah" },
  { code: "PHP", symbol: "₱", label: "PHP (₱)", name: "Philippine Peso" },
  { code: "VND", symbol: "₫", label: "VND (₫)", name: "Vietnamese Dong" },
  { code: "TWD", symbol: "NT$", label: "TWD (NT$)", name: "New Taiwan Dollar" },
  { code: "PKR", symbol: "Rs", label: "PKR (Rs)", name: "Pakistani Rupee" },
  { code: "BDT", symbol: "৳", label: "BDT (৳)", name: "Bangladeshi Taka" },
  { code: "UAH", symbol: "₴", label: "UAH (₴)", name: "Ukrainian Hryvnia" },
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
  // The rest of the backend's baseline table (backend/app/services/currency.py), so a store priced in one of these is not left unconverted.
  CLP: 945.0,
  COP: 4120.0,
  PEN: 3.78,
  QAR: 3.64,
  KWD: 0.308,
  BHD: 0.377,
  OMR: 0.385,
  LKR: 298.0,
  KES: 129.5,
  GHS: 15.8,
  MAD: 9.92,
  UAH: 41.2,
  KZT: 482.0,
  BGN: 1.81,
  RON: 4.6,
  RSD: 108.5,
  ISK: 138.0,
  JOD: 0.709,
  CRC: 518.0,
  UYU: 40.5,
  DZD: 133.5,
  IQD: 1310.0,
  TND: 3.12,
  ARS: 980.0,
};

/** True when there is an exchange rate for the currency. A currency without one (e.g. RUB) is never converted, only shown as it is. */
export const hasExchangeRate = (code?: string | null): boolean => {
  const rate = EXCHANGE_RATES[(code || "USD").toUpperCase().trim()];
  return typeof rate === "number" && rate > 0;
};

/** An amount shown in `currency`: `converted` is false when no exchange rate existed and the amount is the original one in its own currency. */
export interface ShownAmount {
  value: number;
  currency: string;
  converted: boolean;
}

interface CurrencyContextType {
  currency: string;
  setCurrency: (currency: string) => void;
  currencySymbol: string;
  /** The amount in `toCurrency`, or null when either currency has no exchange rate (never a guessed number). 0 for a missing amount. */
  convertPrice: (amount?: number | null, fromCurrency?: string, toCurrency?: string) => number | null;
  /** The amount in `toCurrency` when a rate exists, otherwise the unconverted amount in its own currency; `currency` always names the currency of `value`. */
  convertOrNative: (amount?: number | null, fromCurrency?: string, toCurrency?: string) => ShownAmount;
  formatPrice: (amount?: number | null, fromCurrency?: string, toCurrency?: string) => string;
  /** When the exchange rates were fetched by the server (ISO), null while only the built-in approximate table is in use. */
  ratesAsOf: string | null;
  ratesAreLive: boolean;
}

const CurrencyContext = createContext<CurrencyContextType>({
  currency: "USD",
  setCurrency: () => {},
  currencySymbol: "$",
  convertPrice: () => 0,
  convertOrNative: () => ({ value: 0, currency: "USD", converted: true }),
  formatPrice: () => "$0.00",
  ratesAsOf: null,
  ratesAreLive: false,
});

export const getCurrencySymbol = (c: string): string => {
  const found = SUPPORTED_CURRENCIES.find((item) => item.code === (c || "").toUpperCase());
  // An unlisted currency is labelled with its own code; falling back to "$" would present e.g. RUB amounts as dollars.
  if (found) return found.symbol;
  const code = (c || "").toUpperCase().trim();
  return code ? `${code} ` : "$";
};

export const CurrencyProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [currency, setCurrencyState] = useState<string>("USD");
  // Children's effects run before this one. Without the gate every page fetched its data in USD first and, depending on which reply
  // arrived last, could show USD figures after the saved currency had loaded.
  const [ready, setReady] = useState(false);
  const [rates, setRates] = useState<{ asOf: string | null; live: boolean; version: number }>({ asOf: null, live: false, version: 0 });

  // The exchange rates come from the server (it refreshes them every few hours). The built-in table above is only the offline fallback and is
  // labelled approximate. The last server answer is kept in localStorage so a reload does not start from the old table.
  useEffect(() => {
    const apply = (data: { rates?: Record<string, number>; as_of?: string | null; is_live?: boolean }) => {
      if (!data.rates || Object.keys(data.rates).length < 10) return;
      for (const [code, rate] of Object.entries(data.rates)) {
        if (typeof rate === "number" && rate > 0) EXCHANGE_RATES[code.toUpperCase()] = rate;
      }
      setRates((r) => ({ asOf: data.as_of ?? null, live: !!data.is_live, version: r.version + 1 }));
    };
    try {
      const cached = localStorage.getItem("pricehound_fx_v1");
      if (cached) apply(JSON.parse(cached));
    } catch (e) {
      console.warn("Could not read cached exchange rates", e);
    }
    const controller = new AbortController();
    fetch(`${API_BASE}/currency/rates`, { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data) return;
        apply(data);
        try {
          if (data.is_live) localStorage.setItem("pricehound_fx_v1", JSON.stringify(data));
        } catch (e) {
          console.warn("Could not cache exchange rates", e);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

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

  const convertPrice = useCallback((amount?: number | null, fromCurrency?: string, toCurrency?: string): number | null => {
    if (amount === undefined || amount === null || isNaN(amount) || amount <= 0) {
      return 0;
    }
    const fromCurr = (fromCurrency || "USD").toUpperCase().trim();
    const toCurr = (toCurrency || currency).toUpperCase().trim();

    if (fromCurr === toCurr) {
      return amount;
    }

    // No rate, no number: an unknown currency used to count as 1.0, which showed e.g. 5,000 RUB as 5,000 dollars.
    if (!hasExchangeRate(fromCurr) || !hasExchangeRate(toCurr)) {
      return null;
    }

    const usdAmount = amount / EXCHANGE_RATES[fromCurr];
    return usdAmount * EXCHANGE_RATES[toCurr];
    // eslint-disable-next-line react-hooks/exhaustive-deps -- rates.version marks a change of the (mutated) rates table
  }, [currency, rates.version]);

  const convertOrNative = useCallback((amount?: number | null, fromCurrency?: string, toCurrency?: string): ShownAmount => {
    const fromCurr = (fromCurrency || "USD").toUpperCase().trim();
    const toCurr = (toCurrency || currency).toUpperCase().trim();
    const converted = convertPrice(amount, fromCurr, toCurr);
    if (converted === null) {
      return { value: amount ?? 0, currency: fromCurr, converted: false };
    }
    return { value: converted, currency: toCurr, converted: true };
  }, [currency, convertPrice]);

  const formatPrice = useCallback((amount?: number | null, fromCurrency?: string, toCurrency?: string): string => {
    const shown = convertOrNative(amount, fromCurrency, toCurrency);
    const symbol = getCurrencySymbol(shown.currency);
    return `${symbol}${shown.value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }, [convertOrNative]);

  const value = useMemo(
    () => ({ currency, setCurrency, currencySymbol: getCurrencySymbol(currency), convertPrice, convertOrNative, formatPrice, ratesAsOf: rates.asOf, ratesAreLive: rates.live }),
    [currency, convertPrice, convertOrNative, formatPrice, rates.asOf, rates.live],
  );

  if (!ready) return null;

  return (
    <CurrencyContext.Provider value={value}>
      {children}
    </CurrencyContext.Provider>
  );
};

export const useCurrency = () => useContext(CurrencyContext);
