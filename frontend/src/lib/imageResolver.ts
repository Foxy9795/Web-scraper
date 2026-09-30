/**
 * Clean Image & Store Favicon Resolver for PriceHound Gen 6
 * Pure live data with clean UI icon fallbacks. No AI-generated or mock image files.
 */

export function getProductImageUrl(
  title?: string,
  category?: string,
  imageUrl?: string
): string | null {
  if (imageUrl && imageUrl.trim().length > 0 && !imageUrl.includes("placeholder") && !imageUrl.includes("sample_products")) {
    return imageUrl;
  }
  return null;
}

export function getStoreFaviconUrl(domain: string = ""): string {
  const cleanDomain = domain
    .replace(/^https?:\/\//, "")
    .replace(/^www\./, "")
    .split("/")[0]
    .trim();

  if (cleanDomain && cleanDomain.includes(".")) {
    return `https://www.google.com/s2/favicons?domain=${cleanDomain}&sz=64`;
  }
  return "";
}
