/**
 * Universal Store URL Sanitizer
 *
 * Strips ad-tracking query tags (utm_*, gclid, fbclid, msclkid, etc.),
 * search provenance markers (from=/search, classType, ref, qid, etc.),
 * internal analytics tags (athcpid, spIA, etc.), and scraper/session artifacts.
 *
 * Preserves genuine e-commerce product selectors and variant IDs (e.g. skuId, variant, id, p).
 * Also normalizes empty hashes and strips trailing whitespace.
 */

const TRACKING_PARAM_REGEX =
  /^(utm_.*|gclid|gclsrc|dclid|fbclid|msclkid|zanpid|igshid|mc_eid|twclid|yclid|_ga|_gl|_hsenc|_hsmi|from|classtype|ref|ref_|qid|sr|sprefix|crid|dib|dib_tag|keywords|orig_site|athcpid|athpgid|athcgid|athznid|athena|spia|bffpdpurl|pt|adid|wmlspartner|veh|tag|linkcode|ascsubtag|camp|creative|creativeasin|session-id|session-id-time|sessionid)$/i;

export function cleanStoreUrl(url?: string | null): string {
  if (!url || typeof url !== "string") return "";
  const trimmed = url.trim();
  if (!trimmed) return "";

  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return "";

    // Filter out tracking/session/search provenance keys
    const keysToDelete: string[] = [];
    parsed.searchParams.forEach((_, key) => {
      if (TRACKING_PARAM_REGEX.test(key)) {
        keysToDelete.push(key);
      }
    });

    for (const key of keysToDelete) {
      parsed.searchParams.delete(key);
    }

    // Strip fragment/hash as it often leaks internal UI states or anchor tags
    parsed.hash = "";

    return parsed.toString();
  } catch {
    // If URL parsing fails (e.g. relative path), return as is unless it names a non-http scheme
    return /^[a-z][a-z0-9+.-]*:/i.test(trimmed) ? "" : trimmed;
  }
}
