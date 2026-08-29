"use client";

import React from "react";
import { IOSPageTransition } from "@/components/IOSPageTransition";

export default function Template({ children }: { children: React.ReactNode }) {
  return <IOSPageTransition>{children}</IOSPageTransition>;
}
