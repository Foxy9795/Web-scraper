/**
 * Which picture a URL names, whatever size or quality it asks for (the same rule as the backend's image_identity_key): Flipkart serves each photo twice
 * (?q=60 and ?q=80), Amazon puts the size in the file name (._AC_SL1500_.), CDNs use a size folder. Two URLs with the same key are one photo.
 */
const SIZE_PARAMS = new Set(["q", "w", "h", "wid", "hei", "width", "height", "fmt", "format", "quality", "qlt", "resize", "size", "dpr", "fit", "crop", "auto", "v", "ver", "version"]);

export function imageKey(url: string): string {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return url;
  }
  let host = parsed.hostname.toLowerCase();
  if (host.endsWith("flixcart.com")) host = "flixcart";
  else if (host.endsWith("media-amazon.com") || host.endsWith("ssl-images-amazon.com")) host = "amazon";
  let path = decodeURIComponent(parsed.pathname);
  path = path
    .replace(/\._[A-Za-z0-9,_-]+_\./g, ".")
    .replace(/\/image\/\d+\/\d+\//, "/image/")
    .replace(/\/nb\d+\//, "/nb/")
    .replace(/[-_]\d{2,4}x\d{2,4}(?=\.[a-z]+$)/i, "");
  const kept = Array.from(parsed.searchParams.entries())
    .filter(([k]) => !SIZE_PARAMS.has(k.toLowerCase()) && !k.startsWith("$"))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([k, v]) => `${k}=${v}`)
    .join("&");
  return `${host}${path.toLowerCase()}${kept ? "?" + kept : ""}`;
}

/** One URL per picture, first-seen order. */
export function dedupeImages(urls: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const u of urls) {
    if (!u) continue;
    const key = imageKey(u);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(u);
  }
  return out;
}
