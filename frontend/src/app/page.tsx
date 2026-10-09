import React from "react";
import type { Metadata } from "next";
import HomeClient from "./HomeClient";

export const metadata: Metadata = {
  title: "PriceHound Gen 6 — Autonomous Price Intelligence & Tracking",
  description:
    "Real-time price tracking, historical 90-day charts, and automated cross-store discovery across 850+ enterprise retailers with zero synthetic data.",
  openGraph: {
    title: "PriceHound Gen 6 — Autonomous Price Intelligence",
    description:
      "Track prices live across Amazon, Walmart, Target, Newegg, Nike, Flipkart and 850+ retailers.",
    type: "website",
  },
};

export default function HomePage() {
  return <HomeClient />;
}
