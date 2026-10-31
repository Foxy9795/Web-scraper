"use client";

import React from "react";
import { Check } from "lucide-react";
import type { ArrivalCategory } from "@/lib/api";

/** Many-of-many chooser for the kinds of products the person likes (New arrivals shows more of them). Used on first visit and in Settings. */
export function InterestsPicker({ categories, value, onChange, disabled = false }: { categories: ArrivalCategory[]; value: string[]; onChange: (next: string[]) => void; disabled?: boolean }) {
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Kinds of products you like">
      {categories.map((c) => {
        const on = value.includes(c.id);
        return (
          <button
            key={c.id}
            type="button"
            disabled={disabled}
            aria-pressed={on}
            onClick={() => toggle(c.id)}
            className={`inline-flex min-h-10 items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-medium transition-colors ${
              on ? "border-transparent bg-accent text-[var(--pill-active-text)]" : "border-[var(--border)] bg-[var(--pill-bg)] text-zinc-200 hover:border-[var(--border-hover)]"
            } disabled:opacity-60`}
          >
            {on && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
            {c.label}
          </button>
        );
      })}
    </div>
  );
}
