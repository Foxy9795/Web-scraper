import { getCurrencySymbol } from "@/context/CurrencyContext";

/** A store's own price as "£649.99 GBP": the symbol people know plus the ISO code. A currency without a known symbol is just "CZK 1,200.00". */
export function nativeLabel(code: string, amount: string): string {
  const sym = getCurrencySymbol(code);
  const c = (code || "").toUpperCase().trim();
  return sym.trim().toUpperCase() === c ? `${c} ${amount}` : `${sym}${amount} ${c}`;
}
