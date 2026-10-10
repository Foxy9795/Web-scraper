import React from "react";
import type { Metadata } from "next";
import ProductDetailClient from "./ProductDetailClient";
import { API_BASE } from "@/lib/api";

interface PageProps {
  // Next 15+: route params arrive as a promise
  params: Promise<{
    id: string;
  }>;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { id } = await params;
  try {
    const res = await fetch(`${API_BASE}/products/${id}`, { next: { revalidate: 60 } });
    if (res.ok) {
      const product = await res.json();
      const bestPrice = product.best_price ? `$${product.best_price.toFixed(2)}` : "Live Price";
      return {
        title: `${product.title} — ${bestPrice} | PriceHound`,
        description: `Track live price history and multi-store comparison for ${product.title}. Lowest price tracked across ${product.stores_count || 1} retailers.`,
        openGraph: {
          title: `${product.title} | PriceHound`,
          description: `Compare prices across 850+ stores. Current lowest: ${bestPrice}`,
          images: product.image_url ? [{ url: product.image_url }] : [],
        },
      };
    }
  } catch (err) {
    console.error("Error generating product metadata:", err);
  }

  return {
    title: "Product Detail | PriceHound",
    description: "Autonomous live price comparison and 90-day price history.",
  };
}

export default async function ProductDetailPage({ params }: PageProps) {
  const { id } = await params;
  const productId = parseInt(id, 10);
  return <ProductDetailClient productId={productId} />;
}
