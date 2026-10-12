"use client";

import React from "react";
import { CatalogLanes } from "./CatalogLanes";
import { CatalogReceipt } from "./CatalogReceipt";
import { CatalogTrail } from "./CatalogTrail";
import { CatalogRow } from "./useCatalogRows";

export type CatalogView = "grid" | "lanes" | "receipt" | "trail";

export const CATALOG_VIEWS: { id: CatalogView; label: string }[] = [
  { id: "grid", label: "Grid" },
  { id: "lanes", label: "Lanes" },
  { id: "receipt", label: "Receipt" },
  { id: "trail", label: "Trail" },
];

export const CATALOG_VIEW_STORAGE_KEY = "pricehound_catalog_view";

export function isCatalogView(value: unknown): value is CatalogView {
  return CATALOG_VIEWS.some((v) => v.id === value);
}

/** The non-grid catalog layouts. The grid itself stays in HomeClient (it is the original ProductCard grid). */
export function CatalogViews({ view, rows }: { view: Exclude<CatalogView, "grid">; rows: CatalogRow[] }) {
  if (view === "lanes") return <CatalogLanes rows={rows} />;
  if (view === "receipt") return <CatalogReceipt rows={rows} />;
  return <CatalogTrail rows={rows} />;
}
