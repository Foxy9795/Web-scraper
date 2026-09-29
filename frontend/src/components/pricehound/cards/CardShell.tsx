"use client";

import React from "react";
import { motion } from "framer-motion";

interface CardShellProps {
  children: React.ReactNode;
  className?: string;
  accent?: "emerald" | "amber" | "violet";
  testId?: string;
}

export const CardShell: React.FC<CardShellProps> = ({
  children,
  className = "",
  accent = "emerald",
  testId,
}) => {
  const hoverBorder = {
    emerald: "hover:border-emerald-400/40 hover:shadow-[0_30px_60px_-15px_rgba(16,185,129,0.15)]",
    amber: "hover:border-amber-400/40 hover:shadow-[0_30px_60px_-15px_rgba(245,158,11,0.15)]",
    violet: "hover:border-purple-400/40 hover:shadow-[0_30px_60px_-15px_rgba(168,85,247,0.15)]",
  }[accent];

  return (
    <motion.article
      whileHover={{ y: -6 }}
      transition={{ type: "spring", stiffness: 300, damping: 24 }}
      className={`group relative h-full overflow-hidden rounded-[28px] border border-white/10 bg-[#111217]/90 backdrop-blur-xl transition-[border-color,box-shadow] duration-500 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.8)] ${hoverBorder} ${className}`}
      data-testid={testId}
    >
      {children}
    </motion.article>
  );
};
