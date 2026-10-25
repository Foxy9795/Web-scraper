import { API_BASE } from "./api";

/** Staged pictures (photo lifted off its white backdrop, placed on the theme background) are used for every look except the white pod and "none". */
export function shouldStage(style: string | undefined | null): boolean {
  return false;   // staging is retired: product photos are always the store photo on a white card
}

function stagedParams(imageUrl: string, productId: number | undefined, theme: string, size: number): string {
  const p = new URLSearchParams();
  if (productId) p.set("product_id", String(productId));
  p.set("theme", theme);
  p.set("size", String(Math.max(160, Math.min(1600, Math.round(size)))));
  p.set("url", imageUrl.trim());
  return p.toString();
}

/**
 * `<img src>` for the staged picture. The endpoint answers 307 to the plain proxied photo while it is still generating, so the image always shows;
 * the staged one is served from the next request on. Empty string when there is no picture or it is already a proxy address.
 */
export function stagedSrc(imageUrl: string | undefined | null, productId: number | undefined, theme: string, size = 640, version = 1): string {
  if (!imageUrl || !imageUrl.trim() || imageUrl.includes("/images/proxy?") || imageUrl.includes("/images/staged")) return "";
  return `${API_BASE}/images/staged?${stagedParams(imageUrl, productId, theme, size)}${version > 1 ? `&v=${version}` : ""}`;
}

export function stagedStatusUrl(imageUrl: string, productId: number | undefined, theme: string, size = 640): string {
  return `${API_BASE}/images/staged/status?${stagedParams(imageUrl, productId, theme, size)}`;
}
