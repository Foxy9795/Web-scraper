import React from "react";
import type { Metadata } from "next";
import HomeClient from "./HomeClient";

export const metadata: Metadata = {
  title: "PriceHound | Your tracked prices",
  description:
    "The products you follow, the lowest price right now, and the price history PriceHound has recorded.",
  openGraph: {
    title: "PriceHound | Your tracked prices",
    description: "Track the price of the things you want to buy and see how it has moved.",
    type: "website",
  },
};

export default function HomePage() {
  return <HomeClient />;
}
