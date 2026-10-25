import React from "react";
import type { Metadata } from "next";
import ShareablePriceClient from "./ShareablePriceClient";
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
        title: `${product.title} Price History & Lowest Deal | PriceHound`,
        description: `The recorded price history and store prices for ${product.title}. Current best price: ${bestPrice}`,
        openGraph: {
          title: `${product.title} — Price history | PriceHound`,
          description: `Track real historical prices and avoid inflated sales. Current best: ${bestPrice}`,
          images: product.image_url ? [{ url: product.image_url }] : [],
          type: "website",
        },
        twitter: {
          card: "summary_large_image",
          title: `${product.title} — Live Price History`,
          description: `Current best price: ${bestPrice}. Price history as recorded by PriceHound.`,
          images: product.image_url ? [product.image_url] : [],
        },
      };
    }
  } catch (err) {
    console.error("Error generating shareable metadata:", err);
  }

  return {
    title: "Public Price History | PriceHound",
    description: "Recorded price history and store prices.",
  };
}

export default async function ShareablePricePage({ params }: PageProps) {
  const { id } = await params;
  const productId = parseInt(id, 10);
  return <ShareablePriceClient productId={productId} />;
}
