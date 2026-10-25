/**
 * The reviews line for a listing. Three different facts, never merged:
 *  - not read yet (null / undefined count and no rating),
 *  - the store shows no reviews (count is exactly 0),
 *  - a rating and/or a count the page stated.
 */
export function reviewsLine(rating?: number | null, count?: number | null): string {
  if (count === 0) return "Store shows no reviews";
  const hasRating = typeof rating === "number" && rating > 0;
  const hasCount = typeof count === "number" && count > 0;
  if (!hasRating && !hasCount) return "Reviews not read yet";
  const stars = hasRating ? `${(rating as number).toFixed(1)} / 5` : "";
  const n = hasCount ? `${(count as number).toLocaleString()} review${count === 1 ? "" : "s"}` : "";
  return [stars, n].filter(Boolean).join(" · ");
}
