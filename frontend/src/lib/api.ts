export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  (typeof window !== "undefined"
    ? `${window.location.origin}/api/v1`
    : "http://127.0.0.1:8010/api/v1");



export function getAuthHeaders(): Record<string, string> {

  if (typeof window === "undefined") return {};

  const token = localStorage.getItem("pricehound_token");

  return token ? { Authorization: `Bearer ${token}` } : {};

}



/**

 * Download a file from an authenticated API route. A plain <a href> cannot send the Authorization header, so with login enforced

 * (production) every such link would answer 401; fetch the file with the token and hand the blob to the browser instead.

 */

export async function downloadWithAuth(path: string, filename: string): Promise<void> {

  const res = await fetch(`${API_BASE}${path}`, { headers: getAuthHeaders() });

  if (!res.ok) {

    let detail = res.statusText;

    try {

      detail = (await res.json()).detail || detail;

    } catch {

      /* non-JSON error */

    }

    throw new Error(res.status === 401 ? "Please sign in to download this file." : `Download failed (${res.status}): ${detail}`);

  }

  const url = URL.createObjectURL(await res.blob());

  const link = document.createElement("a");

  link.href = url;

  link.download = filename;

  document.body.appendChild(link);

  link.click();

  link.remove();

  URL.revokeObjectURL(url);

}



/** The proxied picture. `width` (px, longest side) asks for a smaller copy: a catalog card needs ~640, not the 2500 px master. */

export function getOptimizedImageUrl(rawUrl?: string | null, transparent: boolean = false, width?: number): string {

  if (!rawUrl || !rawUrl.trim()) return "";

  const trimmed = rawUrl.trim();

  if (trimmed.includes("/images/proxy?")) return trimmed;

  return `${API_BASE}/images/proxy?transparent=${transparent}&v=gen6_v10${width ? `&w=${width}` : ""}&url=${encodeURIComponent(trimmed)}`;

}





export interface ProductItem {

  id: number;

  title: string;

  canonical_slug: string;

  brand?: string;

  category: string;

  image_url?: string;

  images?: string[];

  store_count: number;

  store_name?: string;

  store_domain?: string;

  store_slug?: string;

  store_tier?: string;

  stock_count?: number;

  /** In `display_currency`; null when no listing could be converted to it (no exchange rate) - then `native_price` / `native_currency` carry the price. */

  best_price?: number | null;

  original_price?: number;

  original_price_converted?: number | null;

  native_price?: number;

  native_original_price?: number;

  native_currency?: string;

  display_currency: string;

  deal_rating: string;

  discount_percent: number | null;

  is_lowest_in_90_days: boolean;

  is_all_time_low?: boolean;

  in_stock?: boolean;

  price_history_preview?: number[];

}



/** The store's own shipping quote / delivery facts for one destination country, with when they were read. */
export interface MarketFacts {
  price?: number | null;
  currency?: string | null;
  delivery_cost?: number | null;
  delivery_text?: string | null;
  ships_to_country?: boolean | null;
  delivery_min_days?: number | null;
  rule_v?: number | null;
  delivery_max_days?: number | null;
  observed_at?: string | null;
  postal?: string | null;
  unavailable?: boolean;
  source?: string | null;
}

export interface StoreListing {

  id: number;

  store_name: string;

  store_domain: string;

  store_tier: string;

  url: string;

  title?: string;

  price?: number;

  currency?: string;

  formatted_price?: string;

  native_price?: number;

  native_original_price?: number;

  native_currency: string;

  /** null when the listing's currency has no exchange rate to `display_currency`; `native_price` is then the price to show. */

  converted_price?: number | null;

  converted_original_price?: number | null;

  converted_formatted?: string;

  discount_percent?: number | null;

  display_currency: string;

  deal_rating?: string;

  is_all_time_low?: boolean;

  in_stock: boolean;

  is_primary?: boolean;

  data_source: string;

  scrape_layer_used?: string;

  /** Where the price came from: PAGE_STRUCTURED | PAGE_DOM | OFFICIAL_API | SEARCH_CARD | THIRD_PARTY_READER */

  price_source?: string | null;

  /** Do the page's other price signals confirm the price? agree | single | conflict */

  price_corroboration?: string | null;

  /** in_stock | out_of_stock | unknown (the last scrape did not say) */

  stock_status?: "in_stock" | "out_of_stock" | "unknown" | string;

  /** Offer details: null/undefined = the store's page did not say. Amounts are in `native_currency`. */

  condition?: "new" | "used" | "refurbished" | string | null;

  /** How used it is, in the store's words ("very good", "acceptable"): only for used / refurbished offers. */

  condition_grade?: string | null;

  seller_name?: string | null;

  seller_type?: "first_party" | "marketplace" | string | null;

  shipping_cost?: number | null; // 0 = free

  shipping_note?: string | null;

  free_shipping_threshold?: number | null;

  landed_price?: number | null; // price + shipping, only when shipping is known

  coupon_text?: string | null;

  coupon_code?: string | null;

  coupon_discount_pct?: number | null;

  coupon_discount_amount?: number | null;

  coupon_price?: number | null; // the price IF the coupon applies

  price_valid_until?: string | null;

  price_offer_expired?: boolean;

  unit_price_text?: string | null;

  subscription_price?: number | null;

  availability_detail?: string | null;
  /** the price was reported only by a third-party reader: shown with a label, never the best price */
  price_unverified?: boolean;

  delivery_text?: string | null; // what the store's page showed about delivery in the user's own browser (extension), never computed

  delivery_location_text?: string | null;

  delivery_observed_at?: string | null;

  ships_to_postal?: boolean | null; // false when the page said it cannot deliver to the location set there
  /** What the store itself said about delivering to a saved address, by country code (read automatically from its storefront). */
  market?: Record<string, MarketFacts | undefined>;

  return_days?: number | null;

  return_policy_text?: string | null;

  delivery_min_days?: number | null; // handling + transit time the store states (not for a particular address)

  delivery_max_days?: number | null;

  scrape_error?: string | null; // set when the latest attempt failed; the listing still shows its last good price

  /** The colour / capacity / size this listing was tracked with: confirmed | unconfirmed (the page no longer states it) | mismatch (held); null = nothing pinned */

  variant_status?: string | null;

  variant_label?: string | null;

  variant_note?: string | null;
  /** the sizes the store page offered (read in the owner's browser) and the size this listing is tracked at */
  size_options?: string[];
  pinned_size?: string | null;

  /** The listing's own picture when the store gave one (falls back to the product image) */

  image_url?: string | null;

  other_offer_price?: number | null; // another seller's offer when the store itself has no buy box (never the listing's own price)

  resolution_layer?: string;

  confidence_score?: number;

  last_scraped_at?: string;

  rating?: number | null;

  /** null = not read; 0 = the store shows no reviews */
  review_count?: number | null;

  deal_metrics?: any;

}







export interface StockEventPoint {

  listing_id: number;

  store_name: string;

  in_stock: boolean;

  stock_status?: string | null;

  recorded_at: string;

}



export interface PriceHistoryPoint {

  id: number;

  listing_id: number;

  store_name: string;

  price: number;

  /** null when `currency` has no exchange rate to the display currency (the point is then left off the charts) */

  converted_price: number | null;

  currency: string;

  is_primary?: boolean;

  data_source: string;

  sale_event?: string;

  recorded_at: string;

}



export interface ProductDetail {

  id: number;

  title: string;

  canonical_name?: string;

  canonical_slug: string;

  brand?: string;

  category: string;

  image_url?: string;

  images?: string[];

  description?: string;

  listings: StoreListing[];

  price_history: PriceHistoryPoint[];

  stock_events?: StockEventPoint[];

  display_currency: string;

  in_stock?: boolean;

  /** null when no listing converts to `display_currency`; `native_best_price` / `native_best_currency` then hold the cheapest listing's own price. */

  best_price?: number | null;

  native_best_price?: number | null;

  native_best_currency?: string | null;

  formatted_best_price?: string;

  stores_count?: number;

}





export interface DealItem {

  product_id: number;

  product_title: string;

  image_url?: string;

  category: string;

  store_name: string;

  store_domain: string;

  url: string;

  native_price: number;

  native_original_price?: number;

  native_currency: string;

  /** null when the listing's currency has no exchange rate to `display_currency`; show `native_price` in `native_currency` then. */

  converted_price: number | null;

  original_price?: number;

  converted_original_price?: number | null;

  display_currency: string;

  discount_percent: number;

  is_lowest_in_90_days: boolean;

  is_all_time_low: boolean;

  deal_rating: string;

  data_source: string;

  /** when this price was actually read (null if unknown) */

  last_scraped_at?: string | null;

}



export interface DealMetrics {

  deal_rating: string;

  discount_percent: number;

  is_lowest_in_90_days: boolean;

  is_all_time_low: boolean;

  lowest_price_90d?: number;

  all_time_low_price?: number;

}



export interface UnmergedProductIssue {

  product1_id: number;

  product1_title: string;

  product2_id: number;

  product2_title: string;

  similarity: number;

}



export interface CurrencyMismatchIssue {

  listing_id: number;

  store_domain: string;

  store_product_currency: string;

  price_history_currency: string;

}



export interface DuplicateDomainIssue {

  domain: string;

  count: number;

}



export interface ZeroPriceIssue {

  listing_id: number;

  store_domain: string;

  url: string;

}



export interface PriceOutlierIssue {

  product_id: number;

  product_title: string;

  outlier_price: number;

  median_price: number;

  ratio: number;

}



export interface GuardrailIssue {

  table: string;

  record_id: number;

  field: string;

  forbidden_value: string;

}



export interface ProvenanceListingIssue {

  listing_id: number;

  store_domain: string;

  url?: string;

  data_source?: string;

  hours_stale?: number;

}



export interface AuditReport {

  status: "pass" | "warn" | "fail" | string;

  is_healthy: boolean;

  unmerged_products: UnmergedProductIssue[];

  currency_mismatches: CurrencyMismatchIssue[];

  rating_coverage: {

    total_listings: number;

    with_ratings: number;

    missing_rating_pct: number;

  };

  duplicate_domains: DuplicateDomainIssue[];

  zero_price_issues: ZeroPriceIssue[];

  provenance_issues: {

    total_listings: number;

    live_scraped_count: number;

    manual_overrides: ProvenanceListingIssue[];

    stale_listings: ProvenanceListingIssue[];

    unavailable_listings: ProvenanceListingIssue[];

  };

  guardrail_issues: GuardrailIssue[];

  price_outliers: PriceOutlierIssue[];

}



export interface StoreItem {

  id: number;

  name: string;

  domain: string;

  slug: string;

  country: string;
  region?: string;

  tier: string;

  status: string;

  total_listings: number;

  active_listings: number;

  verified_product_count: number;

  last_test_success?: boolean | null;

  last_test_error_category?: string | null;

  last_test_failure_reason?: string | null;

  last_test_layer?: string | null;

  last_duration_ms?: number | null;

  last_tested_at?: string | null;

}



// ─────────────────────────────────────────────────────────────────────────────

// Ultra-Fast In-Memory SWR (Stale-While-Revalidate) Cache Layer

// Delivers 0ms instantaneous route transitions and sub-millisecond local responses

// ─────────────────────────────────────────────────────────────────────────────



interface CacheEntry<T> {

  data: T;

  timestamp: number;

}



const memoryCache = new Map<string, CacheEntry<any>>();

const CACHE_TTL_MS = 60 * 1000; // 60 seconds fresh TTL



async function cachedFetch<T>(key: string, fetcher: () => Promise<T>, forceRefresh = false): Promise<T> {

  const cached = memoryCache.get(key);

  const now = Date.now();



  // If cache is fresh and not forcing refresh, return immediately

  if (!forceRefresh && cached && now - cached.timestamp < CACHE_TTL_MS) {

    // Fire background revalidation if older than 10 seconds

    if (now - cached.timestamp > 10 * 1000) {

      fetcher()

        .then((fresh) => memoryCache.set(key, { data: fresh, timestamp: Date.now() }))

        .catch(() => {});

    }

    return cached.data;

  }



  // Fetch fresh data
  try {
    const fresh = await fetcher();
    memoryCache.set(key, { data: fresh, timestamp: Date.now() });
    if (typeof window !== "undefined" && (key.startsWith("products_") || key.startsWith("product_"))) {
      try {
        window.sessionStorage.setItem(key, JSON.stringify(fresh));
        window.sessionStorage.setItem(`${key}__at`, String(Date.now()));      // when this copy was FETCHED: a copy read back later must not look newly fetched
      } catch {}
    }
    return fresh;
  } catch (fetchErr) {
    if (cached?.data) {
      return cached.data;
    }
    throw fetchErr;
  }

}



export function invalidateCache(keyPrefix?: string) {
  if (!keyPrefix) {
    memoryCache.clear();
  } else {
    Array.from(memoryCache.keys()).forEach((k) => {
      if (k.startsWith(keyPrefix)) memoryCache.delete(k);
    });
  }
  // The lists are also kept in sessionStorage (so a page opens with data) and `peekCachedProducts` reads them back as fresh: clearing only the memory copy left a removed
  // product on the catalog until the app was closed and opened again.
  if (typeof window !== "undefined") {
    try {
      const store = window.sessionStorage;
      for (let n = store.length - 1; n >= 0; n--) {
        const k = store.key(n);
        if (k && (keyPrefix ? k.startsWith(keyPrefix) : (k.startsWith("products_") || k.startsWith("product_")))) store.removeItem(k);      // lists and the per-product copies (and their __at stamps)
      }
    } catch {
      /* storage blocked: the memory copy is already cleared */
    }
  }
}





export function peekCachedProducts(
  currency = "USD",
  query = "",
  category = ""
): { products: ProductItem[]; count: number } | undefined {
  const cacheKey = `products_${currency}_${query}_${category}`;
  const entry = memoryCache.get(cacheKey);
  if (entry) return entry.data;
  if (typeof window !== "undefined") {
    try {
      const stored = window.sessionStorage.getItem(cacheKey);
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed && Array.isArray(parsed.products) && parsed.products.length > 0) {
          memoryCache.set(cacheKey, { data: parsed, timestamp: Date.now() });
          return parsed;
        }
      }
    } catch {}
  }
  return undefined;
}



export const fetchProducts = async (

  currency = "USD",

  query = "",

  category = "",

  forceRefresh = false

): Promise<{ products: ProductItem[]; count: number }> => {

  const cacheKey = `products_${currency}_${query}_${category}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const params = new URLSearchParams({ currency, limit: "1000" });

      if (query) params.set("q", query);

      if (category) params.set("category", category);



      const url = `${API_BASE}/products/?${params.toString()}`;
      let res: Response;
      try {
        res = await fetch(url);
      } catch {
        // Transient network hiccup or backend reload: retry once after 350ms
        await new Promise((r) => setTimeout(r, 350));
        res = await fetch(url);
      }

      if (!res.ok) {
        // If origin rewrite failed (e.g. Next dev server proxy hiccup), try direct backend fallback
        if (typeof window !== "undefined" && API_BASE.includes(window.location.origin)) {
          try {
            const fallbackRes = await fetch(`http://127.0.0.1:8010/api/v1/products/?${params.toString()}`);
            if (fallbackRes.ok) return fallbackRes.json();
          } catch {}
        }
        throw new Error(`Failed to fetch products: ${res.status}`);
      }

      return res.json();

    },

    forceRefresh

  );

};



/** The product detail already fetched (for example when the pointer reached its card), or null: lets the page open with its data instead of a spinner. */
export const peekProductDetail = (id: number, currency = "USD"): ProductDetail | null => {
  const hit = memoryCache.get(`product_${id}_${currency}`);
  if (hit && Date.now() - hit.timestamp < CACHE_TTL_MS) return hit.data as ProductDetail;
  if (typeof window !== "undefined") {
    try {
      const stored = window.sessionStorage.getItem(`product_${id}_${currency}`);
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed && parsed.id === id) {
          // The copy keeps its real age (a copy with no recorded age counts as old): the page opens with it at once and `fetchProductDetail` then revalidates it. Re-stamping it with
          // "now" made an old copy look fresh for another full cache period.
          const fetchedAt = Number(window.sessionStorage.getItem(`product_${id}_${currency}__at`)) || 0;
          memoryCache.set(`product_${id}_${currency}`, { data: parsed, timestamp: fetchedAt });
          return parsed as ProductDetail;
        }
      }
    } catch {}
  }
  return null;
};

export const fetchProductDetail = async (

  id: number,

  currency = "USD",

  forceRefresh = false

): Promise<ProductDetail> => {

  const cacheKey = `product_${id}_${currency}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const res = await fetch(`${API_BASE}/products/${id}?currency=${currency}`);

      if (!res.ok) throw new Error("Failed to fetch product details");

      return res.json();

    },

    forceRefresh

  );

};



export const fetchDeals = async (

  currency = "USD",

  category = "",

  forceRefresh = false

): Promise<{ deals: DealItem[] }> => {

  const cacheKey = `deals_${currency}_${category}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const params = new URLSearchParams({ currency });

      if (category) params.set("category", category);



      const res = await fetch(`${API_BASE}/deals/?${params.toString()}`);

      if (!res.ok) throw new Error("Failed to fetch deals");

      return res.json();

    },

    forceRefresh

  );

};



export const fetchStores = async (

  country = "ALL",

  status = "ALL",

  testStatus = "ALL",

  forceRefresh = false

): Promise<{

  stores: StoreItem[];

  total_count: number;

  summary?: {

    total: number;

    passed: number;

    failed: number;

    untested: number;

    pass_rate_pct: number;

  };

}> => {

  const cacheKey = `stores_${country}_${status}_${testStatus}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const params = new URLSearchParams();

      if (country !== "ALL") params.set("country", country);

      if (status !== "ALL") params.set("status", status);

      if (testStatus !== "ALL") params.set("test_status", testStatus);



      const res = await fetch(`${API_BASE}/stores/?${params.toString()}`);

      if (!res.ok) throw new Error("Failed to fetch stores");

      return res.json();

    },

    forceRefresh

  );

};



export const fetchAuditReport = async (forceRefresh = false): Promise<AuditReport> => {

  const cacheKey = "audit_report";

  return cachedFetch(

    cacheKey,

    async () => {

      const res = await fetch(`${API_BASE}/audit/health`);

      if (!res.ok) throw new Error("Failed to fetch audit report");

      return res.json();

    },

    forceRefresh

  );

};



export interface NewArrival {

  title: string;

  url: string;

  image_url?: string | null;

  store_domain: string;

  published_at: string;

  price: number;

  original_price?: number | null;

  currency: string;

  in_stock?: boolean | null;

  discount_percent?: number | null;

  price_drop_percent?: number | null;

  /** Why this product made the list: a real discount, a price drop, scarcity or just newly published. */

  reason?: string;

  /** One of the interest categories (see /discover/new-arrivals `categories`), only when the store's own product type, tags or title name one. */
  category?: string | null;
  category_label?: string | null;
  /** The store's own rating, only when its data states reviews (WooCommerce does; Shopify catalogs carry none). */
  rating?: number | null;
  review_count?: number | null;
  last_seen?: string | null;
  /** [timestamp, price] pairs we recorded for this product (oldest first). */
  history?: [string, number][];


}



export interface ArrivalsSweepStatus {

  stores_known: number;

  stores_checked: number;

  with_catalog: number;

  products_saved: number;

  last_tick?: string | null;
  stores_with_page?: number;
  stores_walled?: number;
  stores_without_list?: number;

}



/** The six best untracked products from the always-on sweep of all registered stores' own catalogs (saved on the server, so this is instant). */

export interface ArrivalCategory {
  id: string;
  label: string;
}

export const fetchNewArrivals = async (limit = 6, interests: string[] = []): Promise<{ items: NewArrival[]; recent?: NewArrival[]; count: number; sweep?: ArrivalsSweepStatus; categories?: ArrivalCategory[] }> => {
  const params = new URLSearchParams({ limit: String(Math.min(limit, 24)) });
  if (interests.length) params.set("interests", interests.join(","));
  const res = await fetch(`${API_BASE}/discover/new-arrivals?${params.toString()}`, { headers: { ...getAuthHeaders() } });
  if (!res.ok) throw new Error("Could not load new arrivals");
  return res.json();
};

export const refreshNewArrivals = async (limit = 6, interests: string[] = []): Promise<{ items: NewArrival[]; recent?: NewArrival[]; count: number; sweep?: ArrivalsSweepStatus; categories?: ArrivalCategory[] }> => {
  const params = new URLSearchParams({ limit: String(Math.min(limit, 24)) });
  if (interests.length) params.set("interests", interests.join(","));
  const res = await fetch(`${API_BASE}/discover/new-arrivals/refresh?${params.toString()}`, {
    method: "POST",
    headers: { ...getAuthHeaders() },
  });
  if (!res.ok) throw new Error("Could not refresh new arrivals");
  return res.json();
};

export const verifyNewArrivalPrice = async (url: string): Promise<{ url: string; verified: boolean; price?: number; original_price?: number | null; currency?: string; in_stock?: boolean | null; last_seen?: string }> => {
  const res = await fetch(`${API_BASE}/discover/new-arrivals/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...getAuthHeaders() },
    body: JSON.stringify({ url }),
  });
  if (!res.ok) throw new Error("Could not verify live price");
  return res.json();
};

/** The New arrivals categories the person chose: null = never asked, [] = asked and chose none. */
export const fetchInterests = async (): Promise<string[] | null> => {
  const res = await fetch(`${API_BASE}/settings`, { headers: { ...getAuthHeaders() }, cache: "no-store" });
  if (!res.ok) throw new Error("Could not load your settings");
  const data = await res.json();
  return Array.isArray(data.interests) ? data.interests : null;
};

export const saveInterests = async (interests: string[]): Promise<string[]> => {
  const res = await fetch(`${API_BASE}/settings`, { method: "PATCH", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body: JSON.stringify({ interests }) });
  if (!res.ok) throw new Error("Could not save your interests");
  const data = await res.json();
  return Array.isArray(data.interests) ? data.interests : [];
};



export const scrapeProductUrl = async (url: string, category?: string) => {

  const res = await fetch(`${API_BASE}/products/scrape`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ url, category }),

  });

  if (!res.ok) {

    const errorData = await res.json().catch(() => ({}));

    throw new Error(errorData.detail || "Failed to scrape product URL");

  }

  invalidateCache("product_");

  invalidateCache("products_");

  return res.json();

};





/**

 * Track a product with live progress: the server streams what the scraper is really doing (`stage` events), then one `done` or `error`.

 * Falls back to the plain request if the streaming endpoint is not available.

 */

export const scrapeProductStream = async (url: string, onStage: (label: string) => void) => {

  const res = await fetch(`${API_BASE}/products/scrape/stream`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ url }),

  });

  if (res.status === 404 || res.status === 405) return scrapeProductUrl(url);

  if (!res.ok || !res.body) {

    const errorData = await res.json().catch(() => ({}));

    throw new Error(errorData.detail || "Failed to scrape product URL");

  }

  const reader = res.body.getReader();

  const decoder = new TextDecoder();

  let buffer = "";

  let result: any = null;

  while (true) {

    const { done, value } = await reader.read();

    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    let cut: number;

    while ((cut = buffer.indexOf("\n\n")) >= 0) {

      const block = buffer.slice(0, cut);

      buffer = buffer.slice(cut + 2);

      const line = block.split("\n").find((l) => l.startsWith("data: "));

      if (!line) continue;

      const event = JSON.parse(line.slice(6));

      if (event.event === "stage") onStage(event.label);

      else if (event.event === "error") throw new Error(event.message || "Could not read this product page.");

      else if (event.event === "done") result = event;

    }

  }

  if (!result) throw new Error("The connection closed before the product page was read. Try again.");

  invalidateCache("product_");

  invalidateCache("products_");

  return result;

};





export const discoverStoresForProduct = async (productId: number) => {

  const res = await fetch(`${API_BASE}/products/${productId}/discover`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

  });

  if (!res.ok) {

    const errorData = await res.json().catch(() => ({}));

    throw new Error(errorData.detail || "Failed to run cross-store auto discovery");

  }

  invalidateCache(`product_${productId}`);

  return res.json();

};



export const liveCrossStoreSearch = async (query: string, currency = "USD") => {

  const params = new URLSearchParams({ q: query, currency });

  const res = await fetch(`${API_BASE}/compare/discover?${params.toString()}`);

  if (!res.ok) throw new Error("Failed to execute live cross-store search");

  return res.json();

};



export const triggerProductRescrape = async (url?: string, productId?: number) => {

  if (productId) {

    const res = await fetch(`${API_BASE}/products/${productId}/rescrape`, {

      method: "POST",

      headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    });

    if (!res.ok) {

      const errorData = await res.json().catch(() => ({}));

      throw new Error(errorData.detail || "Failed to rescrape product stores");

    }

    invalidateCache(`product_${productId}`);

    invalidateCache("products_");

    return res.json();

  } else if (url) {

    const res = await fetch(`${API_BASE}/products/scrape`, {

      method: "POST",

      headers: { "Content-Type": "application/json", ...getAuthHeaders() },

      body: JSON.stringify({ url }),

    });

    if (!res.ok) {

      const errorData = await res.json().catch(() => ({}));

      throw new Error(errorData.detail || "Failed to rescrape product URL");

    }

    invalidateCache("products_");

    return res.json();

  }

};





export const deleteProduct = async (productId: number) => {

  const res = await fetch(`${API_BASE}/products/${productId}`, {

    method: "DELETE",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

  });

  if (!res.ok) {

    const errorData = await res.json().catch(() => ({}));

    throw new Error(errorData.detail || "Failed to delete product");

  }

  invalidateCache();

  return res.json();

};



export type ProductSummary = ProductItem;

export type ProductListItem = ProductItem;



export const api = {

  getProducts: fetchProducts,

  listProducts: fetchProducts,

  getProduct: fetchProductDetail,

  getProductDetail: fetchProductDetail,

  getDeals: fetchDeals,

  getStores: fetchStores,

  getAuditReport: fetchAuditReport,

  getAuditHealth: fetchAuditReport,

  scrapeProduct: scrapeProductUrl,

  scrapeProductUrl: scrapeProductUrl,

  discoverCompetitors: discoverStoresForProduct,

  deleteProduct: deleteProduct,

  liveSearch: liveCrossStoreSearch,

  rescrape: triggerProductRescrape,

  search: async (q: string, category?: string, live?: boolean) => {

    const data = await fetchProducts("USD", q, category, live);

    return data.products;

  },



  createAlert: async (

    productId: number,

    targetPrice: number,

    channel: string = "browser",

    currency: string = "USD",

    alertType: string = "TARGET_PRICE",

    thresholdValue?: number,

    notifyOnRestock?: boolean

  ) => {

    const res = await fetch(`${API_BASE}/alerts/`, {

      method: "POST",

      headers: { "Content-Type": "application/json", ...getAuthHeaders() },

      body: JSON.stringify({

        product_id: productId,

        target_price: targetPrice,

        currency,

        channel,

        alert_type: alertType,

        threshold_value: thresholdValue,

        notify_on_restock: notifyOnRestock,

      }),

    });

    if (!res.ok) {

      const err = await res.json().catch(() => ({}));

      throw new Error(err.detail || "Failed to create price alert");

    }

    return res.json();

  },

  getAlerts: async () => {

    const res = await fetch(`${API_BASE}/alerts/`, { headers: getAuthHeaders() });

    if (!res.ok) return [];

    return res.json();

  },

  deleteAlert: async (alertId: number) => {

    const res = await fetch(`${API_BASE}/alerts/${alertId}`, {

      method: "DELETE",

      headers: getAuthHeaders(),

    });

    return res.json();

  },

};



export interface GhostPricePersona {

  id: string;

  name: string;

  device: string;

  os: string;

  browser: string;

  price: number;

  currency: string;

  price_diff: number;

  status: string;

  is_lowest: boolean;

  recommendation: string;

  badge_color: string;

}



export interface GhostPricingData {

  tested?: boolean;

  has_discrimination: boolean;

  discrimination_level: string;

  base_price: number;

  lowest_price: number;

  max_savings_amount: number;

  max_savings_pct: number;

  optimal_persona: string;

  actionable_tip: string;

  personas: GhostPricePersona[];

  analyzed_at: string;

}



export interface PriceMatchClaim {

  target_store: string;

  target_domain: string;

  target_price: number;

  target_url: string;

  competitor_store: string;

  competitor_domain: string;

  competitor_price: number;

  competitor_url: string;

  savings_amount: number;

  savings_pct: number;

  currency: string;

  is_policy_matched: boolean;

  policy_name: string;

  policy_url: string;

  chat_support_url: string;

  phone_number: string;

  max_post_purchase_days: number;

  claim_script: string;

}



export interface PriceMatchData {

  is_eligible: boolean;

  total_claims_found: number;

  best_savings_amount: number;

  best_savings_pct: number;

  primary_claim: PriceMatchClaim | null;

  all_claims: PriceMatchClaim[];

  generated_at: string;

  /** why there is nothing to claim (for example, only one store is tracked) */

  message?: string;

}



export interface GeoMarket {

  country_code: string;

  country_name: string;

  flag: string;

  currency: string;

  currency_symbol: string;

  retailer: string;

  native_price: number;

  base_in_user_currency: number;

  shipping_cost: number;

  customs_duty: number;

  vat_refund: number;

  total_landed_cost: number;

  net_savings_amount: number;

  net_savings_pct: number;

  is_cheaper_than_local: boolean;

  is_best_global_deal: boolean;

  duty_note: string;

  vat_note: string;

}



export interface GeoArbitrageData {

  is_estimate?: boolean;

  disclaimer?: string;

  has_arbitrage: boolean;

  user_currency: string;

  local_baseline_cost: number;

  best_global_market: string;

  best_global_flag: string;

  best_landed_cost: number;

  max_global_savings: number;

  max_global_savings_pct: number;

  actionable_insight: string;

  markets: GeoMarket[];

  calculated_at: string;

}



export interface UnitMetric {

  metric_name: string;

  unit: string;

  value: string;

  raw_value: number;

  benchmark_rating: string;

  spec_extracted: string;

}



export interface SpecIntelligenceData {

  spec_integrity_score: number;

  shrinkflation_risk_level: string;

  downgrade_flags: string[];

  is_spec_verified: boolean;

  unit_metrics: UnitMetric[];

  verdict: string;

  analyzed_at: string;

}



export interface DepreciationPoint {

  month: number;

  label: string;

  resale_value: number;

  retained_pct: number;

  depreciated_amount: number;

  cost_per_month: number;

  currency: string;

}



export interface DepreciationData {

  category_model: string;

  purchase_price: number;

  currency: string;

  optimal_exit_month: number;

  exit_recommendation: string;

  one_year_resale_value: number;

  one_year_cost_per_month: number;

  two_year_resale_value: number;

  two_year_cost_per_month: number;

  timeline: DepreciationPoint[];

  calculated_at: string;

}



export interface HistorySummary {
  price_changes: number;
  checks: number;
  span_days: number;
  label: string | null;
}

export interface DiscountAuthenticityData {

  enough_history?: boolean;

  current_price?: number;

  advertised_original_price?: number | null;

  advertised_discount_pct?: number;

  is_fake_discount?: boolean;

  inflation_gap?: number;

  historical_avg_price?: number;

  historical_min_price?: number;

  historical_max_price?: number;

  authentic_discount_vs_avg?: number;

  verdict?: string;

  verdict_label?: string;

  badge_color?: string;

  explanation?: string;

  stacking_tips?: string[];

  /** Real counts of the listing the figures are worked out from: `label` is 'N price changes, checked M times over D days' (null when nothing is recorded). */

  history_summary?: HistorySummary;

  data_points_analyzed?: number;

}



export interface SentimentDriftData {

  product_title?: string;

  overall_rating?: number | null;

  review_count?: number;

  recent_30d_rating?: number | null;

  rating_delta?: number;

  drift_status?: string;

  drift_label?: string;

  badge_color?: string;

  warning_flag?: boolean;

  recent_reviews_count?: number;

  summary?: string;

}



export interface CrossStoreArbitrageOpportunity {

  cheaper_store: string;

  cheaper_price: number;

  cheaper_url: string;

  higher_store: string;

  higher_price: number;

  higher_url: string;

  savings_amount: number;

  savings_percent: number;

  currency: string;

}



export interface CrossStoreArbitrageData {

  has_arbitrage: boolean;

  product_title: string;

  user_currency: string;

  lowest_price: number;

  lowest_store: string;

  lowest_store_url: string;

  highest_price: number;

  highest_store: string;

  max_savings_amount: number;

  max_savings_percent: number;

  headline: string;

  all_opportunities: CrossStoreArbitrageOpportunity[];

  detected_at: string;

}



export interface ForecastPoint {

  day: number;

  label: string;

  price: number;

}



export interface PriceForecastData {

  current_price: number;

  currency: string;

  verdict: string;

  verdict_label: string;

  confidence_score: number;

  badge_color: string;

  trend_direction: string;

  expected_drop_pct: number;

  projected_price_7d: number;

  projected_price_14d: number;

  projected_price_30d: number;

  volatility_score: number;

  price_floor: number;

  price_ceiling: number;

  cycle_days?: number | null;

  actionable_insight: string;

  data_points_analyzed: number;

  forecast_points: ForecastPoint[];

}



export interface VariantItem {

  variant_key: string;

  attributes: Record<string, string>;

  lowest_price: number;

  highest_price: number;

  best_store: string;

  best_url: string;

  store_count: number;

  in_stock: boolean;

  price_delta?: number;

}



export interface VariantMatrixData {

  has_variants: boolean;

  user_currency: string;

  total_variants_found: number;

  baseline_price?: number;

  variants: VariantItem[];

}



export interface AIDossierData {

  configured: boolean;

  recommendation: "BUY NOW" | "WAIT" | "NEUTRAL" | "DON'T BUY";

  verdict: string;

  confidence_score: number;

  is_fake_discount: boolean;

  fake_discount_explanation?: string;

  optimal_target_price?: number | null;

  key_takeaways: string[];

  model_used: string;

  ai_used?: boolean;

  ai_rejected?: boolean;

  evidence_note?: string;

  ai_available?: boolean;

  ai_calls_left_today?: number;

  gemini_configured?: boolean;

  /** Name of the model running on this computer (Ollama), when set up; it answers instead of Gemini. */

  local_model?: string | null;

  from_cache?: boolean;

}



export interface PriceMovement {

  readings: number;

  span_days: number;

  lowest: number | null;

  highest: number | null;

  change_24h: { amount: number; percent: number; from_price: number; hours_between: number } | null;

  trend: "FLASH_DROP" | "RAPID_DROP" | "DECLINING" | "STABLE" | "RISING" | null;

  volatility: number | null;

  unusually_low: boolean | null;

  z_score: number | null;

  reasons: Record<string, string>;

}



export interface VariantRow {

  variant_id: string | null;

  title: string;

  options: Record<string, string>;

  sku: string | null;

  price: number | null;

  original_price: number | null;

  currency: string | null;

  price_converted: number | null;

  original_price_converted: number | null;

  in_stock: boolean | null;

  image_url: string | null;

}



export interface OfferExtras {

  volume_tiers: { min_quantity: number; max_quantity: number | null; unit_price: number; unit_price_converted: number | null }[];

  min_order_quantity: number | null;

  price_hidden_until_cart: string | null;

}



export interface VariantsResponse {

  extras?: OfferExtras;

  listing_currency?: string | null;

  product_id: number;

  url: string;

  has_variants: boolean;

  source?: string;

  currency?: string | null;

  currency_from_listing?: boolean;

  display_currency: string;

  total_variants?: number;

  priced_variants?: number;

  min_price?: number | null;

  max_price?: number | null;

  min_price_converted?: number | null;

  max_price_converted?: number | null;

  in_stock_variants?: number | null;

  stock_known_for?: number;

  options?: Record<string, string[]>;

  variants?: VariantRow[];

}



export async function fetchProductVariants(productId: number, currency: string = "USD", storedOnly = false): Promise<VariantsResponse & { not_read_yet?: boolean }> {

  const res = await fetch(`${API_BASE}/products/${productId}/variants?currency=${encodeURIComponent(currency)}${storedOnly ? "&stored_only=true" : ""}`, { cache: "no-store" });

  if (!res.ok) {

    let detail = res.statusText;

    try {

      detail = (await res.json()).detail || detail;

    } catch {

      /* non-JSON error */

    }

    throw new Error(detail);

  }

  return res.json();

}



export interface CompareRow {

  url: string;

  store_domain: string | null;

  ok: boolean;

  error?: string;

  title?: string;

  currency?: string;

  price?: number;

  /** null when the page's currency has no exchange rate to the display currency; `price` / `currency` always carry the page's own amount. */

  price_converted?: number | null;

  in_stock?: boolean | null;

  shipping_stated?: boolean;

  shipping?: number | null;

  shipping_converted?: number | null;

  landed?: number | null;

  landed_converted?: number | null;

  same_product?: boolean;

  difference?: string | null;

  /** True when the row answers from what PriceHound already stored for a tracked link (no store page was requested). */

  from_stored?: boolean;

  stored_at?: string | null;

}



export interface CompareResponse {

  rows: CompareRow[];

  summary: {

    /** The currency the summary's figures are in: the requested one, or the pages' own currency when no exchange rate existed. */

    display_currency: string;

    read: number;

    failed: number;

    comparable: number;

    cheapest_url: string | null;

    cheapest_price?: number;

    spread_amount?: number;

    spread_percent?: number;

    shipping_unstated_for?: number;

    cheapest_landed_url?: string;

  };

}



export async function compareStoreLinks(urls: string[], currency: string = "USD"): Promise<CompareResponse> {

  const res = await fetch(`${API_BASE}/products/compare`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ urls, currency }),

  });

  if (!res.ok) {

    let detail = res.statusText;

    try {

      const body = await res.json();

      detail = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg?: string }) => d.msg).join("; ") : detail;

    } catch {

      /* non-JSON error */

    }

    throw new Error(detail);

  }

  return res.json();

}



export interface IntelligenceSuiteData {

  product_id: number;

  product_title: string;

  /** The currency every figure below is in: the requested one, or the store's own currency when no exchange rate existed. */

  currency: string;

  requested_currency?: string;

  /** Set when `currency` is not the requested one (says why); otherwise null. */

  currency_note?: string | null;

  /** Priced listings that could not be converted to `currency` (no exchange rate), at their own price in their own currency. */

  unconverted_listings?: { store_name: string; store_domain: string; native_price: number; native_currency: string; url: string; in_stock: boolean }[];

  ghost_pricing: GhostPricingData;

  price_match: PriceMatchData;

  geo_arbitrage: GeoArbitrageData;

  spec_intelligence: SpecIntelligenceData;

  depreciation: DepreciationData;

  discount_authenticity?: DiscountAuthenticityData;

  sentiment_drift?: SentimentDriftData;

  cross_store_arbitrage?: CrossStoreArbitrageData;

  price_forecast?: PriceForecastData;

  variant_matrix?: VariantMatrixData;

  ai_dossier?: AIDossierData;

  price_movement?: PriceMovement;

  history_summary?: HistorySummary;

}



export async function fetchProductIntelligence(

  productId: number,

  currency: string = "USD"

): Promise<IntelligenceSuiteData> {

  const res = await fetch(`${API_BASE}/intelligence/${productId}/suite?currency=${encodeURIComponent(currency)}`, {

    cache: "no-store"

  });

  if (!res.ok) {

    throw new Error(`Failed to fetch product intelligence: ${res.statusText}`);

  }

  return res.json();

}



/** The only call that sends a product to Google Gemini: made when the user presses "Ask Gemini". Cached and capped per day by the server. */










// ─────────────────────────────────────────────────────────────────────────────

// PRODUCT GROUPS & PROJECT BUNDLES

// ─────────────────────────────────────────────────────────────────────────────



export interface GroupPreviewItem {

  product_id: number;

  title: string;

  image_url?: string;

  unit_price: number;

}



export interface BudgetAnalysis {

  target_budget: number;

  current_total: number;

  remaining_budget: number;

  utilization_percent: number;

  status: "UNDER_BUDGET" | "ON_TARGET" | "OVER_BUDGET" | string;

  status_label: string;

  badge_color: "emerald" | "rose" | "amber" | string;

}



export interface ProductGroupSummary {

  id: number;

  name: string;

  slug: string;

  description?: string;

  icon: string;

  color: string;

  target_budget?: number;

  is_smart: boolean;

  item_count: number;

  best_split_total: number;

  total_msrp: number;

  total_savings: number;

  total_savings_percent: number;

  budget_analysis?: BudgetAnalysis;

  currency: string;

  preview_items: GroupPreviewItem[];

  created_at?: string;

}



export interface GroupItemDetail {

  item_id: number;

  product_id: number;

  title: string;

  brand?: string;

  category?: string;

  image_url?: string;

  quantity: number;

  notes?: string;

  unit_price: number;

  total_price: number;

  unit_original_price?: number;

  best_store_name: string;

  best_store_domain: string;

  best_url: string;

  in_stock: boolean;

  available_listings_count: number;

}



export interface SingleStoreBasket {

  store_name: string;

  store_domain: string;

  store_tier: string;

  items_available: number;

  total_items: number;

  coverage_percent: number;

  has_full_coverage: boolean;

  total_cost: number;

  price_difference_vs_split: number;

  price_difference_pct: number;

}



export interface ProductGroupDetail {

  group_id: number;

  name: string;

  slug: string;

  description?: string;

  icon: string;

  color: string;

  currency: string;

  item_count: number;

  items: GroupItemDetail[];

  best_split_total: number;

  total_msrp: number;

  total_savings: number;

  total_savings_percent: number;

  single_store_baskets: SingleStoreBasket[];

  budget_analysis?: BudgetAnalysis;

}



export interface SmartGroupSuggestion {

  id: string;

  name: string;

  icon: string;

  color: string;

  description: string;

  product_ids: number[];

  product_count: number;

  sample_products: Array<{ id: number; title: string; image_url?: string }>;

  is_smart: boolean;

  smart_filter: string;

}



export async function fetchGroups(

  currency: string = "USD",

  forceRefresh: boolean = false

): Promise<{ groups: ProductGroupSummary[]; count: number; currency: string }> {

  const cacheKey = `groups_${currency}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const res = await fetch(`${API_BASE}/groups/?currency=${encodeURIComponent(currency)}`, {

        headers: getAuthHeaders()

      });

      if (res.status === 401) {

        // Graceful unauthenticated fallback for public guests

        return { groups: [], count: 0, currency };

      }

      if (!res.ok) throw new Error("Failed to fetch product groups");

      return res.json();

    },

    forceRefresh

  );

}



export async function fetchGroupDetail(

  groupId: number,

  currency: string = "USD",

  forceRefresh: boolean = false

): Promise<ProductGroupDetail> {

  const cacheKey = `group_${groupId}_${currency}`;

  return cachedFetch(

    cacheKey,

    async () => {

      const res = await fetch(`${API_BASE}/groups/${groupId}?currency=${encodeURIComponent(currency)}`, {

        headers: getAuthHeaders()

      });

      if (!res.ok) throw new Error("Failed to fetch group details");

      return res.json();

    },

    forceRefresh

  );

}



export async function fetchGroupSuggestions(): Promise<{ suggestions: SmartGroupSuggestion[]; count: number }> {

  const res = await fetch(`${API_BASE}/groups/suggestions`, {

    headers: getAuthHeaders()

  });

  if (res.status === 401) {

    return { suggestions: [], count: 0 };

  }

  if (!res.ok) throw new Error("Failed to fetch smart group suggestions");

  return res.json();

}



export async function createGroup(payload: {

  name: string;

  description?: string;

  icon?: string;

  color?: string;

  target_budget?: number;

  is_smart?: boolean;

  smart_filter?: string;

  product_ids?: number[];

}, currency: string = "USD"): Promise<ProductGroupDetail> {

  const res = await fetch(`${API_BASE}/groups/?currency=${encodeURIComponent(currency)}`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload)

  });

  if (!res.ok) {

    const err = await res.json().catch(() => ({}));

    throw new Error(err.detail || "Failed to create group");

  }

  invalidateCache("groups_");

  return res.json();

}



export async function updateGroup(

  groupId: number,

  payload: {

    name?: string;

    description?: string;

    icon?: string;

    color?: string;

    target_budget?: number;

  },

  currency: string = "USD"

): Promise<ProductGroupDetail> {

  const res = await fetch(`${API_BASE}/groups/${groupId}?currency=${encodeURIComponent(currency)}`, {

    method: "PATCH",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload)

  });

  if (!res.ok) {

    const err = await res.json().catch(() => ({}));

    throw new Error(err.detail || "Failed to update group");

  }

  invalidateCache("groups_");

  invalidateCache(`group_${groupId}`);

  return res.json();

}



export async function deleteGroup(groupId: number): Promise<void> {

  const res = await fetch(`${API_BASE}/groups/${groupId}`, {

    method: "DELETE",

    headers: getAuthHeaders()

  });

  if (!res.ok) {

    const err = await res.json().catch(() => ({}));

    throw new Error(err.detail || "Failed to delete group");

  }

  invalidateCache("groups_");

  invalidateCache(`group_${groupId}`);

}



export async function addProductToGroup(

  groupId: number,

  productId: number,

  quantity: number = 1,

  notes?: string,

  currency: string = "USD"

): Promise<ProductGroupDetail> {

  const res = await fetch(`${API_BASE}/groups/${groupId}/items?currency=${encodeURIComponent(currency)}`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ product_id: productId, quantity, notes })

  });

  if (!res.ok) {

    const err = await res.json().catch(() => ({}));

    throw new Error(err.detail || "Failed to add product to group");

  }

  invalidateCache("groups_");

  invalidateCache(`group_${groupId}`);

  return res.json();

}



export async function removeProductFromGroup(

  groupId: number,

  productId: number,

  currency: string = "USD"

): Promise<ProductGroupDetail> {

  const res = await fetch(`${API_BASE}/groups/${groupId}/items/${productId}?currency=${encodeURIComponent(currency)}`, {

    method: "DELETE",

    headers: getAuthHeaders()

  });

  if (!res.ok) {

    const err = await res.json().catch(() => ({}));

    throw new Error(err.detail || "Failed to remove product from group");

  }

  invalidateCache("groups_");

  invalidateCache(`group_${groupId}`);

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// SCRAPER HEALTH & FORENSIC TELEMETRY

// ─────────────────────────────────────────────────────────────────────────────



export interface StoreHealthMetric {

  store_id: number;

  store_name: string;

  domain: string;

  tier: string;

  total_attempts: number;

  successes: number;

  failures: number;

  success_rate: number;

  health_status: "HEALTHY" | "DEGRADED" | "CRITICAL_FAIL" | "NEVER_ATTEMPTED" | string;

  last_attempted_at?: string;

  last_success_at?: string;

  last_layer?: string;

  most_common_failure?: string;

  winning_selectors: Record<string, number>;

  failure_categories?: Record<string, number>;

  selector_drift_events?: number;

  selector_drift_rate_pct?: number;

  needs_attention?: boolean;

  failure_reasons: Record<string, number>;

}



export interface ScrapeHealthReport {

  summary: {

    total_stores: number;

    healthy_stores: number;

    degraded_stores: number;

    never_attempted_stores: number;

    global_total_attempts: number;

    global_total_success: number;

    global_total_failures: number;

    global_success_rate: number;

  };

  stores: StoreHealthMetric[];

  generated_at: string;

}



export interface StoreDiagnostics {
  sweep: ArrivalsSweepStatus;
  banned_hosts: { count: number; hosts: Array<{ host: string; since?: string; reason?: string }> };
  domain_strategies: { count: number; by_layer: Record<string, number>; hosts: Array<{ host: string; layer?: string }> };
}

export const fetchStoreDiagnostics = async (): Promise<StoreDiagnostics> => {
  const res = await fetch(`${API_BASE}/audit/store-diagnostics`, { headers: { ...getAuthHeaders() }, cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch store diagnostics");
  return res.json();
};

export const fetchScrapeHealthReport = async (forceRefresh = false): Promise<ScrapeHealthReport> => {

  const cacheKey = "scrape_health_report";

  return cachedFetch(

    cacheKey,

    async () => {

      const res = await fetch(`${API_BASE}/audit/scrape-health`);

      if (!res.ok) throw new Error("Failed to fetch scrape health telemetry");

      return res.json();

    },

    forceRefresh

  );

};



// ─────────────────────────────────────────────────────────────────────────────

// 1. PERSONAL API KEY & DATA EXPORTS

// ─────────────────────────────────────────────────────────────────────────────



export interface PersonalApiKeyStatus {

  has_key: boolean;

  masked_key?: string | null;

  created_at?: string | null;

}



export interface GenerateApiKeyResponse {

  success: boolean;

  api_key: string;

  created_at: string;

  warning: string;

}



export async function getPersonalApiKeyStatus(): Promise<PersonalApiKeyStatus> {

  const res = await fetch(`${API_BASE}/user/api-key`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) {

    if (res.status === 401) return { has_key: false };

    throw new Error("Failed to get API key status");

  }

  return res.json();

}



export async function generatePersonalApiKey(): Promise<GenerateApiKeyResponse> {

  const res = await fetch(`${API_BASE}/user/api-key`, {

    method: "POST",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to generate API key");

  return res.json();

}



export async function revokePersonalApiKey(): Promise<{ success: boolean; message: string }> {

  const res = await fetch(`${API_BASE}/user/api-key`, {

    method: "DELETE",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to revoke API key");

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 2. ALERT DIGEST & BATCHING CADENCE

// ─────────────────────────────────────────────────────────────────────────────



export interface DigestItem {

  id: number;

  product_id: number;

  product_title: string;

  old_price?: number;

  new_price?: number;

  target_price?: number;

  currency: string;

  store_name: string;

  url: string;

  event_type: string;

  queued_at: string;

}



export interface DigestSummary {

  total_items: number;

  drops_count: number;

  restocks_count: number;

  subject: string;

  html: string;      // never inject this: it contains scraped product titles

  markdown: string;

}



export interface DigestPendingResponse {

  digest_frequency: "instant" | "daily" | "weekly" | string;

  pending_count: number;

  summary: DigestSummary;

  items: DigestItem[];

}



export const EMPTY_DIGEST_SUMMARY: DigestSummary = { total_items: 0, drops_count: 0, restocks_count: 0, subject: "", html: "", markdown: "" };



export async function getPendingDigest(): Promise<DigestPendingResponse> {

  const res = await fetch(`${API_BASE}/digest/pending`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) {

    if (res.status === 401) {

      return { digest_frequency: "instant", pending_count: 0, summary: EMPTY_DIGEST_SUMMARY, items: [] };

    }

    throw new Error("Failed to fetch pending digest queue");

  }

  return res.json();

}



export async function updateDigestPreferences(frequency: "instant" | "daily" | "weekly"): Promise<{

  success: boolean;

  digest_frequency: string;

  message: string;

}> {

  const res = await fetch(`${API_BASE}/digest/preferences`, {

    method: "PUT",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ frequency }),

  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(res.status === 429 ? "Too many changes in a row, wait a minute and try again." : (typeof body?.detail === "string" ? body.detail : `Could not save (error ${res.status})`));
  }

  return res.json();

}



export async function triggerSendDigestNow(): Promise<{

  success: boolean;

  dispatched: boolean;

  message: string;

  dispatched_count?: number;

}> {

  const res = await fetch(`${API_BASE}/digest/send-now`, {

    method: "POST",

    headers: getAuthHeaders(),

  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(res.status === 429 ? "Too many requests, wait a minute and try again." : (typeof body?.detail === "string" ? body.detail : `Could not send (error ${res.status})`));
  }

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 3. POST-PURCHASE RETROSPECTIVE & PRICE PROTECTION

// ─────────────────────────────────────────────────────────────────────────────



export interface PurchaseRetrospectiveItem {

  id: number;

  product_id: number;

  product_title: string;

  product_image_url?: string;

  store_name: string;

  purchase_price: number;

  current_lowest_price: number;

  currency: string;

  purchased_at: string;

  price_change_amount: number;

  price_change_pct: number;

  has_dropped: boolean;

  price_protection_eligible: boolean;

  price_protection_refund_potential: number;

  notes?: string;

  badge?: string;

}



export async function listUserPurchases(): Promise<PurchaseRetrospectiveItem[]> {

  const res = await fetch(`${API_BASE}/purchases`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) {

    if (res.status === 401) return [];

    throw new Error("Failed to load user purchases");

  }

  return res.json();

}



export async function recordUserPurchase(payload: {

  product_id: number;

  purchase_price: number;

  currency?: string;

  store_name?: string;

  notes?: string;

}): Promise<{ success: boolean; id: number }> {

  const res = await fetch(`${API_BASE}/purchases`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload),

  });

  if (!res.ok) throw new Error("Failed to record purchase");

  return res.json();

}



export async function deleteUserPurchase(purchaseId: number): Promise<{ success: boolean }> {

  const res = await fetch(`${API_BASE}/purchases/${purchaseId}`, {

    method: "DELETE",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to delete purchase record");

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 4. HARDWARE SPEC RADAR ALERTS

// ─────────────────────────────────────────────────────────────────────────────



export interface SpecAlertItem {

  id: number;

  title: string;

  category?: string;

  target_price: number;

  currency: string;

  formatted_target_price: string;

  spec_criteria: Record<string, any>;

  is_active: boolean;

  last_triggered_at?: string;

  created_at: string;

}



export interface SpecAlertMatchesResponse {

  alert_id: number;

  title: string;

  target_price: number;

  currency: string;

  matches_count: number;

  matches: Array<{

    product_id: number;

    title: string;

    best_price: number;

    currency: string;

    matching_specs: Record<string, any>;

  }>;

}



export async function listSpecAlerts(): Promise<SpecAlertItem[]> {

  const res = await fetch(`${API_BASE}/spec-alerts`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) {

    if (res.status === 401) return [];

    throw new Error("Failed to load spec radar alerts");

  }

  return res.json();

}



export async function createSpecAlert(payload: {

  title: string;

  target_price: number;

  currency?: string;

  category?: string;

  spec_criteria: Record<string, any>;

}): Promise<{ success: boolean; id: number; title: string }> {

  const res = await fetch(`${API_BASE}/spec-alerts`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload),

  });

  if (!res.ok) throw new Error("Failed to create spec radar alert");

  return res.json();

}



export async function getSpecAlertMatches(alertId: number): Promise<SpecAlertMatchesResponse> {

  const res = await fetch(`${API_BASE}/spec-alerts/${alertId}/matches`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to fetch matching products for spec alert");

  return res.json();

}



export async function deleteSpecAlert(alertId: number): Promise<{ success: boolean }> {

  const res = await fetch(`${API_BASE}/spec-alerts/${alertId}`, {

    method: "DELETE",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to delete spec alert");

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 5. WHOLESALE SESSION & COOKIE VAULT

// ─────────────────────────────────────────────────────────────────────────────



export interface VaultSessionItem {

  domain: string;

  updated_at: string;

  expires_at?: string;

  note?: string;

}



export async function listVaultSessions(): Promise<VaultSessionItem[]> {

  const res = await fetch(`${API_BASE}/vault/sessions`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) {

    if (res.status === 401) return [];

    throw new Error("Failed to list vault sessions");

  }

  return res.json();

}



export async function saveVaultSession(payload: {

  domain: string;

  cookies: Record<string, string>;

  headers?: Record<string, string>;

  note?: string;

}): Promise<{ success: boolean; domain: string; message: string }> {

  const res = await fetch(`${API_BASE}/vault/sessions`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload),

  });

  if (!res.ok) throw new Error("Failed to save vault session credentials");

  return res.json();

}



export async function deleteVaultSession(domain: string): Promise<{ success: boolean }> {

  const res = await fetch(`${API_BASE}/vault/sessions/${encodeURIComponent(domain)}`, {

    method: "DELETE",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to delete vault session");

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 6. CROWD-SOURCED DEAL NOTES & SHOPPING TIPS

// ─────────────────────────────────────────────────────────────────────────────



export interface DealNoteItem {

  id: number;

  store_product_id: number;

  author_name: string;

  note_type: string;

  content: string;

  upvotes: number;

  downvotes: number;

  verified_count: number;

  helpfulness_score: number;

  created_at: string;

}



export async function getListingDealNotes(storeProductId: number): Promise<DealNoteItem[]> {

  const res = await fetch(`${API_BASE}/deal-notes/listing/${storeProductId}`);

  if (!res.ok) return [];

  return res.json();

}



export async function createDealNote(payload: {

  store_product_id: number;

  note_type?: string;

  content: string;

}): Promise<{ success: boolean; id: number }> {

  const res = await fetch(`${API_BASE}/deal-notes`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify(payload),

  });

  if (!res.ok) throw new Error("Failed to post deal tip");

  return res.json();

}



export async function voteDealNote(

  noteId: number,

  voteType: "upvote" | "downvote" | "worked_for_me"

): Promise<{ success: boolean }> {

  const res = await fetch(`${API_BASE}/deal-notes/${noteId}/vote`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ vote_type: voteType }),

  });

  if (!res.ok) throw new Error("Failed to record vote");

  return res.json();

}



// ─────────────────────────────────────────────────────────────────────────────

// 7. PRODUCT REVIEWS & HIGH-PRECISION CATALOG SEARCH

// ─────────────────────────────────────────────────────────────────────────────



export async function fetchProductReviews(productId: number): Promise<{

  product_id: number;

  product_title: string;

  reviews: any[];

  total_reviews: number;

}> {

  const res = await fetch(`${API_BASE}/reviews/product/${productId}`);

  if (!res.ok) throw new Error("Failed to fetch product reviews");

  return res.json();

}



export async function triggerReviewScrape(productId: number): Promise<any> {

  const res = await fetch(`${API_BASE}/reviews/product/${productId}/scrape`, {

    method: "POST",

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to trigger review scrape");

  return res.json();

}



export async function searchCatalog(params: {

  q?: string;

  category?: string;

  min_price?: number;

  max_price?: number;

  in_stock_only?: boolean;

  sort?: string;

}): Promise<any[]> {

  const qp = new URLSearchParams();

  if (params.q) qp.set("q", params.q);

  if (params.category) qp.set("category", params.category);

  if (params.min_price != null) qp.set("min_price", String(params.min_price));

  if (params.max_price != null) qp.set("max_price", String(params.max_price));

  if (params.in_stock_only) qp.set("in_stock_only", "true");

  if (params.sort) qp.set("sort", params.sort);

  const res = await fetch(`${API_BASE}/search?${qp.toString()}`, {

    headers: getAuthHeaders(),

  });

  if (!res.ok) throw new Error("Failed to search catalog");

  return res.json();

}











// ─── Background jobs (re-scrape all stores / discover more stores): they keep running when the page is closed ───

export type JobKind = "rescrape" | "discover";

export interface JobEvent {

  seq: number;

  at: string;

  type: string; // started | searching | search_done | candidate | verifying | store_found | start | store_done | finished

  [key: string]: unknown;

}

export interface ScrapeJob {

  id: string;

  product_id: number;

  kind: JobKind;

  status: "running" | "done" | "failed" | "cancelled";

  started_at: string;

  finished_at: string | null;

  events: JobEvent[];

  last_seq: number;

  result: (Record<string, unknown> & { telemetry?: Record<string, unknown> }) | null;

  error: string | null;

}



const jobError = async (res: Response, fallback: string): Promise<never> => {

  const body = await res.json().catch(() => ({}));

  throw new Error(body.detail || fallback);

};



export const startProductJob = async (productId: number, kind: JobKind): Promise<ScrapeJob> => {

  const res = await fetch(`${API_BASE}/products/${productId}/jobs`, {

    method: "POST",

    headers: { "Content-Type": "application/json", ...getAuthHeaders() },

    body: JSON.stringify({ kind }),

  });

  if (!res.ok) return jobError(res, "Could not start the job");

  return res.json();

};



export const fetchProductJobs = async (productId: number): Promise<{ running: ScrapeJob[]; latest: Partial<Record<JobKind, ScrapeJob>> }> => {

  const res = await fetch(`${API_BASE}/products/${productId}/jobs/active`, { headers: getAuthHeaders(), cache: "no-store" });

  if (!res.ok) return jobError(res, "Could not read the running jobs");

  return res.json();

};



export const fetchJob = async (jobId: string, since = 0): Promise<ScrapeJob> => {

  const res = await fetch(`${API_BASE}/jobs/${jobId}?since=${since}`, { headers: getAuthHeaders(), cache: "no-store" });

  if (!res.ok) return jobError(res, "Could not read the job");

  return res.json();

};



export const cancelJob = async (jobId: string): Promise<void> => {

  await fetch(`${API_BASE}/jobs/${jobId}`, { method: "DELETE", headers: getAuthHeaders() });

};



// ─── Addresses and shipping profiles ───

export interface SavedAddress {

  id: number;

  label: string;

  recipient?: string | null;

  line1?: string | null;

  line2?: string | null;

  city?: string | null;

  state?: string | null;

  postal_code: string;

  country: string;
  region?: string;

  phone?: string | null;

  is_default: boolean;

}

export type AddressInput = Omit<SavedAddress, "id" | "is_default"> & { is_default?: boolean };



export interface ShippingProfile {

  id: number;

  name: string;

  kind: "forwarder" | "courier" | "other";

  rates_url?: string | null;

  ship_from_country?: string | null;

  ship_to_country?: string | null;

  currency: string;

  fee_flat?: number | null;

  fee_per_kg?: number | null;

  fee_percent_of_price?: number | null;

  notes?: string | null;

}

export type ShippingProfileInput = Omit<ShippingProfile, "id">;



async function jsonOrThrow<T>(res: Response, fallback: string): Promise<T> {

  if (!res.ok) {

    const body = await res.json().catch(() => ({}));

    const detail = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg?: string }) => d.msg).join("; ") : fallback;

    throw new Error(detail || fallback);

  }

  return res.status === 204 ? (undefined as T) : res.json();

}

const jsonHeaders = () => ({ "Content-Type": "application/json", ...getAuthHeaders() });



export const fetchAddresses = async (): Promise<SavedAddress[]> =>

  (await jsonOrThrow<{ addresses: SavedAddress[] }>(await fetch(`${API_BASE}/addresses`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not load addresses")).addresses;

export const createAddress = async (a: AddressInput): Promise<SavedAddress> =>

  jsonOrThrow(await fetch(`${API_BASE}/addresses`, { method: "POST", headers: jsonHeaders(), body: JSON.stringify(a) }), "Could not save the address");

export const updateAddress = async (id: number, a: AddressInput): Promise<SavedAddress> =>

  jsonOrThrow(await fetch(`${API_BASE}/addresses/${id}`, { method: "PUT", headers: jsonHeaders(), body: JSON.stringify(a) }), "Could not save the address");

export const deleteAddress = async (id: number): Promise<void> =>

  jsonOrThrow(await fetch(`${API_BASE}/addresses/${id}`, { method: "DELETE", headers: getAuthHeaders() }), "Could not delete the address");

export const setDefaultAddress = async (id: number): Promise<SavedAddress> =>

  jsonOrThrow(await fetch(`${API_BASE}/addresses/${id}/default`, { method: "POST", headers: getAuthHeaders() }), "Could not change the default address");



export const fetchShippingProfiles = async (): Promise<ShippingProfile[]> =>

  (await jsonOrThrow<{ profiles: ShippingProfile[] }>(await fetch(`${API_BASE}/shipping/profiles`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not load shipping profiles")).profiles;

export const createShippingProfile = async (p: ShippingProfileInput): Promise<ShippingProfile> =>

  jsonOrThrow(await fetch(`${API_BASE}/shipping/profiles`, { method: "POST", headers: jsonHeaders(), body: JSON.stringify(p) }), "Could not save the shipping profile");

export const updateShippingProfile = async (id: number, p: ShippingProfileInput): Promise<ShippingProfile> =>

  jsonOrThrow(await fetch(`${API_BASE}/shipping/profiles/${id}`, { method: "PUT", headers: jsonHeaders(), body: JSON.stringify(p) }), "Could not save the shipping profile");

export const deleteShippingProfile = async (id: number): Promise<void> =>

  jsonOrThrow(await fetch(`${API_BASE}/shipping/profiles/${id}`, { method: "DELETE", headers: getAuthHeaders() }), "Could not delete the shipping profile");



// ─── Linking two tracked products that are really one ───

export interface PossibleMatch {

  id: number;

  title: string;

  image_url?: string | null;

  similarity: number;

  stores: string[];

  shares_stores: string[];

  difference: string | null;

  /** The words only this product's title has / only the other title has. */

  differing_words?: { only_here: string[]; only_there: string[] };

  same_part_number: boolean;

}

export const fetchPossibleMatches = async (productId: number, q?: string): Promise<PossibleMatch[]> =>

  (await jsonOrThrow<{ suggestions: PossibleMatch[] }>(await fetch(`${API_BASE}/products/${productId}/possible-matches${q ? `?q=${encodeURIComponent(q)}` : ""}`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not look for matches")).suggestions;

export const mergeProducts = async (sourceId: number, targetId: number): Promise<{ target_id: number; moved_listings: number; skipped: { url: string; reason: string }[]; source_removed: boolean }> => {

  invalidateCache("product_");

  invalidateCache("products_");

  return jsonOrThrow(await fetch(`${API_BASE}/products/${sourceId}/merge-into/${targetId}`, { method: "POST", headers: getAuthHeaders() }), "Could not link the products");

};



export const linkStoreToProduct = async (productId: number, url: string): Promise<any> => {

  invalidateCache("product_");

  invalidateCache("products_");

  const res = await fetch(`${API_BASE}/products/${productId}/link-store`, {

    method: "POST",

    headers: { ...getAuthHeaders(), "Content-Type": "application/json" },

    body: JSON.stringify({ url })

  });

  return jsonOrThrow(res, "Could not link this store to the product.");

};

export const unlinkStoreListing = async (productId: number, listingId: number): Promise<any> => {
  invalidateCache("product_");
  invalidateCache("products_");
  const res = await fetch(`${API_BASE}/products/${productId}/listings/${listingId}`, {
    method: "DELETE",
    headers: getAuthHeaders(),
  });
  return jsonOrThrow(res, "Could not remove this store listing.");
};



export interface SpecRow {
  name: string;
  a: string | null;
  b: string | null;
  /** true: the same value, false: different, null: only one product states it */
  same: boolean | null;
  a_source?: string | null;
  b_source?: string | null;

  /** 'same' | 'different' | 'only_a' | 'only_b': decided by the backend (unit- and format-aware); 'same' rows are hidden by "only differences". */

  status?: 'same' | 'different' | 'only_a' | 'only_b';

  /** The same specification as other stores state it, when they differ from the shown value. */

  a_alt?: { value: string; source?: string | null }[];

  b_alt?: { value: string; source?: string | null }[];
}

export interface CompareProductCard {
  id: number;
  title: string;
  brand?: string | null;
  category?: string | null;
  image_url?: string | null;
  best_price: number | null;
  best_store: string | null;
  currency: string;
  stores: { store: string; url: string; price: number | null; native_price: number; native_currency: string; in_stock: boolean | null }[];
  /** cost per TB / unit / 100 g from figures the title states, at the best price; empty when it states none */
  unit_costs?: { kind: string; label: string; value: number; currency: string; read_from: string }[];
  spec_sources: string[];
  spec_count: number;

  /** ISO time the stored specifications were read (null when none were stored). */

  stored_at?: string | null;

  from_stored?: boolean;

  stale?: boolean;

  needs_fetch?: boolean;
}

export interface ProductVsProduct {
  a: CompareProductCard;
  b: CompareProductCard;
  specs: SpecRow[];
  summary: { compared: number; different: number; same: number; only_a: number; only_b: number };

  needs_fetch?: boolean;

  stale?: boolean;
}

/** Two different tracked products side by side: every specification either states, read from the stores' pages. */
export const compareProductSpecs = async (a: number, b: number, currency: string, refresh = false): Promise<ProductVsProduct> =>
  jsonOrThrow<ProductVsProduct>(await fetch(`${API_BASE}/compare/specs?a=${a}&b=${b}&currency=${encodeURIComponent(currency)}${refresh ? "&refresh=true" : ""}`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not compare these products.");


// ---- Stored-data insights (backend/app/api/insights.py): nothing here contacts a store ----
export interface StoredInsights {
  product_id: number;
  currency: string;
  volume_tiers: {
    store: string;
    url: string;
    currency: string | null;
    read_at: string | null;
    min_order_quantity: number | null;
    price_hidden_until_cart: boolean | null;
    tiers: { min_quantity: number; max_quantity: number | null; unit_price: number; unit_price_converted: number | null }[];
  }[];
  effective_prices: {
    store: string;
    url: string;
    listed_price: number;
    effective_price: number;
    listed_price_converted: number | null;
    effective_price_converted: number | null;
    saving: number;
    coupon_code: string | null;
    how_to_apply: string | null;
    valid_until: string | null;
  }[];
  review_trend: {
    available: boolean;
    reviews_stored: number;
    recent_count: number;
    older_count: number;
    recent_days: number;
    recent_mean: number | null;
    older_mean: number | null;
    delta: number | null;
    verdict: "lower" | "higher" | "no_clear_change" | null;
    reason: string | null;
  };
  unit_costs: { store: string; items: { kind: string; label: string; value: number; currency: string; read_from: string }[] } | null;
}

export const fetchStoredInsights = async (productId: number, currency: string): Promise<StoredInsights> =>
  jsonOrThrow<StoredInsights>(await fetch(`${API_BASE}/insights/product/${productId}?currency=${encodeURIComponent(currency)}`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not load the stored insights.");

/** URL of the downloadable price-match dossier (markdown) built from the stored listings. */
export const priceMatchDossierUrl = (productId: number, currency: string): string =>
  `${API_BASE}/insights/product/${productId}/price-match?format=markdown&currency=${encodeURIComponent(currency)}`;

