import React from "react";
import type { Metadata } from "next";
import HomeClient from "./HomeClient";

export const metadata: Metadata = {
  title: "PriceHound | Price Comparison, Re-engineered",
  description:
    "The products you track, the price each store showed, and when it was read.",
  openGraph: {
    title: "PriceHound | Price Comparison, Re-engineered",
    description:
      "Track prices live across Amazon, Walmart, Target, Newegg, Nike, Flipkart and 850+ retailers.",
    type: "website",
  },
};

export default function HomePage() {
  return <HomeClient />;
}
