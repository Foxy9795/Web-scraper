import React from "react";
import { ProductItem } from "@/lib/api";

export interface ArchetypeLayoutProps {
  products: ProductItem[];
  isLoading: boolean;
  currencySymbol: string;
  selectedCategory: string;
  setSelectedCategory: (cat: string) => void;
  categories: string[];
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  onSearchSubmit: (e: React.FormEvent) => void;
  sortBy: "default" | "discount" | "price_asc" | "price_desc" | "stores";
  setSortBy: (sort: any) => void;
  onQuickView: (productId: number) => void;
  onRefresh: () => void;
}
