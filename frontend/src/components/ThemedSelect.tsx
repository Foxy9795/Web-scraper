"use client";

import React, { useId } from "react";

export interface ThemedSelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

interface ThemedSelectProps extends Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "onChange" | "value" | "children"> {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: ThemedSelectOption[];
  /** Visually hide the label (it stays available to screen readers). */
  hideLabel?: boolean;
  wrapperClassName?: string;
}

/** A native <select> that follows the active theme (colours, focus ring, chevron) with a real <label>. Shared by every dropdown in the app. */
export function ThemedSelect({ label, value, onChange, options, hideLabel = false, wrapperClassName = "", className = "", id, ...rest }: ThemedSelectProps) {
  const autoId = useId();
  const selectId = id ?? `select-${autoId}`;
  return (
    <div className={wrapperClassName}>
      <label htmlFor={selectId} className={hideLabel ? "sr-only" : "block text-[11px] font-semibold uppercase tracking-wider text-[var(--foreground-muted)] mb-1"}>
        {label}
      </label>
      <select id={selectId} value={value} onChange={(e) => onChange(e.target.value)} className={`ph-select ${className}`} {...rest}>
        {options.map((o) => (
          <option key={o.value} value={o.value} disabled={o.disabled}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export default ThemedSelect;
