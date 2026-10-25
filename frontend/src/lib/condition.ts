/** "Used - very good" / "Refurbished - excellent" for a listing that is not new; null for new items (nothing to say). */
export function conditionLabel(l: { condition?: string | null; condition_grade?: string | null }): string | null {
  const c = (l.condition || "").toLowerCase();
  if (c !== "used" && c !== "refurbished") return null;
  const base = c === "used" ? "Used" : "Refurbished";
  return l.condition_grade ? `${base} · ${l.condition_grade}` : base;
}
