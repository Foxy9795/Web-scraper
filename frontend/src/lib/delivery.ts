import { API_BASE, getAuthHeaders } from "@/lib/api";

/** Where a number came from. NOT_STATED means nothing could be read: the reason is shown instead of a figure. */
export type Basis = "STORE_CART_QUOTE" | "STORE_PAGE_STATED" | "POLICY_TABLE" | "RATE_CARD" | "USER_ENTERED" | "NOT_STATED";

export type LegKey = "store_to_dest" | "store_to_forwarder" | "forwarder_fee" | "intl_leg" | "duties";

export interface RateCardLabel {
  slug: string;
  name: string;
  kind: string;
  source_url?: string | null;
  captured_at?: string | null;
  unverified_example: boolean;
  stale: boolean;
  age_days?: number | null;
}

export interface RouteComponent {
  leg: LegKey;
  /** amount = a figure; not_stated = could not be read (see reason); na = not part of this route; blocked = the store does not ship there */
  state: "amount" | "not_stated" | "na" | "blocked";
  /** in the destination currency */
  amount: number | null;
  amount_native: number | null;
  currency: string | null;
  basis: Basis | null;
  provider: string | null;
  observed_at: string | null;
  reason: string | null;
  inputs: Record<string, unknown>;
  min_days: number | null;
  max_days: number | null;
}

export interface VsLocal {
  state: "compared" | "incomplete" | "no_local" | "is_local" | "no_address";
  diff: number | null;
  text: string;
  local_store?: string;
  known_exceeds_local?: boolean;
}

export interface RouteRow {
  id: string;
  kind: "local" | "direct" | "forwarder";
  label: string;
  provider: string | null;
  components: Record<LegKey, RouteComponent>;
  /** only when every part is known */
  total: number | null;
  /** sum of the parts that are known (a lower bound while `complete` is false) */
  total_known: number;
  complete: boolean;
  missing: string[];
  blocked: string | null;
  days: { min: number | null; max: number | null };
  unverified_example: boolean;
  rate_card: RateCardLabel | null;
  vs_local: VsLocal | null;
}

export interface StoreRoutes {
  listing_id: number;
  store_name: string;
  store_country: string | null;
  url: string;
  in_stock: boolean | null;
  condition?: string | null;
  condition_grade?: string | null;
  price: { amount: number | null; amount_native: number | null; currency: string; reason: string | null };
  price_unverified: boolean;
  location_used: { kind: "saved_address" | "fallback_probe" | "none"; label?: string; country?: string; postcode?: string; note?: string } | null;
  routes: RouteRow[];
  cheapest_route_id: string | null;
  route_diff: { direct_minus_forwarder: number; text: string } | null;
  missing: string[];
}

export interface WeightInfo {
  weight_kg: number | null;
  weight_kind: string | null;
  dims_cm: number[] | null;
  source: string | null;
  status: "ok" | "conflicting" | "not_stated" | "override";
  spread_pct: number | null;
  updated_at: string | null;
  reason: string | null;
}

export interface ThreeFeeResponse {
  refreshing?: boolean;
  product_id: number;
  address: { id: number; label: string; postal_code: string; country: string; state?: string | null } | null;
  destination: { country: string; postal: string; key: string; geo?: { found: boolean; place?: string; state?: string; district?: string; source?: string; reason?: string } | null } | null;
  location: { kind: "saved_address" | "fallback_probe" | "none"; note: string | null };
  currency: string | null;
  weight: WeightInfo;
  stores: StoreRoutes[];
  summary: { currency: string; cheapest: { store: string; route: string; kind: string; total: number; listing_id: number } | null; local_best: { store: string; total: number } | null; text: string };
  rate_cards: RateCardLabel[];
  fx: { source: string; live: boolean };
  disclaimer: string;
}

export const fetchThreeFee = async (productId: number, addressId?: number | null, weightOverrideKg?: number | null): Promise<ThreeFeeResponse> => {
  const params = new URLSearchParams({ product_id: String(productId) });
  if (addressId) params.set("address_id", String(addressId));
  if (weightOverrideKg) params.set("weight_kg", String(weightOverrideKg));
  const res = await fetch(`${API_BASE}/shipping/landed?${params.toString()}`, { headers: getAuthHeaders(), cache: "no-store" });
  if (!res.ok) {
    let detail = "Could not work out the delivery costs";
    try {
      detail = (await res.json())?.detail ?? detail;
    } catch {
      /* keep the generic message */
    }
    throw new Error(typeof detail === "string" ? detail : "Could not work out the delivery costs");
  }
  return res.json();
};

export const BASIS_LABEL: Record<Basis, string> = {
  STORE_CART_QUOTE: "store cart quote",
  STORE_PAGE_STATED: "stated on store page",
  POLICY_TABLE: "policy table",
  RATE_CARD: "rate card",
  USER_ENTERED: "your entry",
  NOT_STATED: "not stated",
};
