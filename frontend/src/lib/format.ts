/** One number format for every price on screen: thousands separators and exactly two decimals ("1,210.48"). */
export const fmt2 = (n: number): string => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
