import { API_BASE, getAuthHeaders } from "./api";

/** One product a store's own search showed. Saved exactly like this (backend/app/services/search_archive.py documents every field). */
export interface SearchItem {
  item_id?: string;
  rank: number;
  title: string;
  url: string;
  image_url?: string | null;
  price?: number | null;
  currency?: string | null;
  in_stock?: boolean | null;
  stock?: "in_stock" | "out_of_stock" | "not_stated";
  /** `accessory` = a case, film, cable, guide... (the page hides these until asked); `kind_reason` is the word that gave it away. */
  /** The store's own rating and how many people gave it, only when the card stated them. */
  rating?: number | null;
  review_count?: number | null;
  /** Where the store itself listed it (1 = first) and a "best match" score from the title, that position and the rating. */
  store_pos?: number | null;
  relevance?: number | null;
  /** The kind of product the title names (fashion, electronics, toys...), or null when it names none. */
  category?: string | null;
  kind?: "product" | "accessory";
  kind_reason?: string | null;
  store_name: string;
  store_domain: string;
  store_country?: string | null;
  store_region: string;
  found_at: string;
  source: "store_own_search";
  price_status: "search_result_unverified";
  query: string;
}

/** Names of the product kinds (the server's `category` ids). */
export const KIND_LABEL: Record<string, string> = {
  fashion: "fashion and shoes", electronics: "electronics and gaming", home: "home and kitchen", beauty: "beauty and personal care", grocery: "grocery and gourmet",
  toys: "toys and hobbies", sports: "sports and outdoors", books: "books and stationery", pets: "pets", baby: "baby and kids", jewellery: "jewellery and watches",
  auto: "cars, bikes and tools", garden: "garden and DIY", health: "health and wellness", art: "art, crafts and music", office: "office and school",
};

export interface SavedSearchHead {
  schema_version: number;
  search_id: string;
  query: string;
  scope: "relevant_stores" | "all_stores";
  started_at: string;
  finished_at: string;
  status: "complete" | "stopped" | "failed";
  stores_registered: number;
  stores_asked: number;
  stores_answered: number;
  stores_with_products: number;
  products: number;
  store_status_counts?: Record<string, number>;
}

export interface SavedSearch extends SavedSearchHead {
  items: SearchItem[];
}

export const REGION_LABEL: Record<string, string> = {
  US: "United States",
  IN: "India",
  UK: "United Kingdom",
  EU: "Europe",
  JP: "Japan",
  CA: "Canada",
  AU: "Australia",
  OTHER: "Rest of world",
};

async function ok<T>(res: Response, message: string): Promise<T> {
  if (!res.ok) {
    let detail = message;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* keep the generic message */
    }
    throw new Error(res.status === 429 && detail === message ? "Too many requests, wait a moment." : detail);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const fetchSearchHistory = async (): Promise<SavedSearchHead[]> =>
  (await ok<{ searches: SavedSearchHead[] }>(await fetch(`${API_BASE}/search/history`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not load the saved searches")).searches;

export const fetchSavedSearch = async (id: string): Promise<SavedSearch> =>
  ok<SavedSearch>(await fetch(`${API_BASE}/search/history/${encodeURIComponent(id)}`, { headers: getAuthHeaders(), cache: "no-store" }), "Could not open that search");

export const deleteSavedSearch = async (id: string): Promise<void> =>
  ok<void>(await fetch(`${API_BASE}/search/history/${encodeURIComponent(id)}`, { method: "DELETE", headers: getAuthHeaders() }), "Could not delete that search");

export interface LiveRead {
  search_id: string;
  query: string;
  status: "running" | "complete" | "stopped" | "failed";
  done: number;
  total: number;
  items: SearchItem[];
  next: number;
  products: number;
  store_status_counts?: Record<string, number>;
  stores_with_products: number;
}

export interface RunningSearch {
  search_id: string;
  query: string;
  done: number;
  total: number;
  products: number;
}

/** Starts a search on the server. It runs there by itself (each store gets 60 seconds); read it with `readLiveSearch`. */
export const startStoreSearch = async (query: string): Promise<{ search_id: string; query: string; stores_asked: number; reused?: boolean; started_at?: string }> => {
  const params = new URLSearchParams({ q: query });
  return ok(await fetch(`${API_BASE}/search/live/start?${params.toString()}`, { method: "POST", headers: getAuthHeaders() }), "The search is not available");
};

export const readLiveSearch = async (id: string, since: number): Promise<LiveRead | null> => {
  const res = await fetch(`${API_BASE}/search/live/${encodeURIComponent(id)}?since=${since}`, { headers: getAuthHeaders(), cache: "no-store" });
  if (res.status === 404) return null;
  return ok<LiveRead>(res, "Could not read the search");
};

export const stopLiveSearch = async (id: string): Promise<void> => {
  await fetch(`${API_BASE}/search/live/${encodeURIComponent(id)}/stop`, { method: "POST", headers: getAuthHeaders() }).catch(() => undefined);
};

export interface SearchGroup {
  group_id: string;
  item_ids: string[];
  stores: number;
  basis: string;
  confidence: number;
}

/** Which of these results are the same product in different stores (reads no store). */
export const fetchSearchGroups = async (items: SearchItem[]): Promise<SearchGroup[]> => {
  const body = { items: items.filter((i) => i.item_id).map((i) => ({ item_id: i.item_id, title: i.title, url: i.url, store_domain: i.store_domain })) };
  const r = await ok<{ groups: SearchGroup[] }>(
    await fetch(`${API_BASE}/search/groups`, { method: "POST", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body: JSON.stringify(body) }),
    "Could not group the results",
  );
  return r.groups;
};

export const fetchRunningSearches =async (): Promise<RunningSearch[]> => {
  try {
    return (await ok<{ running: RunningSearch[] }>(await fetch(`${API_BASE}/search/live`, { headers: getAuthHeaders(), cache: "no-store" }), "")).running;
  } catch {
    return [];
  }
};
