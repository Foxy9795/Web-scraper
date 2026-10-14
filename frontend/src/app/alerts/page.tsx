import React from "react";
import type { Metadata } from "next";
import AlertsClient from "./AlertsClient";

export const metadata: Metadata = {
  title: "Price alerts | PriceHound",
  description: "The price alerts you have set, what each one is waiting for, and how far the price is from your target.",
};

export default function AlertsPage() {
  return <AlertsClient />;
}
