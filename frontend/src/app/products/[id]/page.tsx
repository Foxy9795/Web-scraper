import React from "react";
import type { Metadata } from "next";
import ProductDetailClient from "./ProductDetailClient";

interface PageProps {
  // Next 15+: route params arrive as a promise
  params: Promise<{
    id: string;
  }>;
}

// A static title: fetching the whole product on the server just for a <title> doubled every product page load (the page itself sets the real title
// as soon as it has the product).
export const metadata: Metadata = {
  title: "Product | PriceHound",
  description: "Prices at each store and the price history PriceHound has recorded.",
};

export default async function ProductDetailPage({ params }: PageProps) {
  const { id } = await params;
  const productId = parseInt(id, 10);
  return <ProductDetailClient productId={productId} />;
}
