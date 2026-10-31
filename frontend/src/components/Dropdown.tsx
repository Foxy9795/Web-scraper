"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, Search } from "lucide-react";

export type DropdownOption = { value: string; label: string; hint?: string };

/**
 * A styled drop-down that replaces the browser's own list: it opens from its button with a soft spring, closes on a click anywhere else or Escape,
 * moves with the arrow keys, and can have a search box (for long lists such as currencies). `align` says which edge of the button the list lines up with.
 */
export function Dropdown({
  value,
  options,
  onChange,
  ariaLabel,
  searchable = false,
  align = "left",
  buttonClassName = "",
  renderButton,
  listClassName = "w-56",
}: {
  value: string;
  options: DropdownOption[];
  onChange: (v: string) => void;
  ariaLabel: string;
  searchable?: boolean;
  align?: "left" | "right";
  buttonClassName?: string;
  renderButton?: (current: DropdownOption | undefined, open: boolean) => React.ReactNode;
  listClassName?: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const current = options.find((o) => o.value === value);

  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? options.filter((o) => o.label.toLowerCase().includes(t) || o.value.toLowerCase().includes(t) || (o.hint ?? "").toLowerCase().includes(t)) : options;
  }, [options, q]);

  useEffect(() => {
    if (!open) return undefined;
    const away = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open]);

  useEffect(() => {
    if (open) {
      setQ("");
      setActive(Math.max(0, options.findIndex((o) => o.value === value)));
      if (searchable) window.setTimeout(() => search.current?.focus(), 30);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const pick = (v: string) => {
    onChange(v);
    setOpen(false);
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      setOpen(false);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(shown.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Enter" && open && shown[active]) {
      e.preventDefault();
      pick(shown[active].value);
    }
  };

  return (
    <div ref={box} className="relative inline-block" onKeyDown={onKey}>
      <button type="button" aria-label={ariaLabel} aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen((v) => !v)} className={buttonClassName}>
        {renderButton ? (
          renderButton(current, open)
        ) : (
          <>
            <span>{current?.label ?? value}</span>
            <ChevronDown className={`h-3.5 w-3.5 transition-transform duration-300 ${open ? "rotate-180" : ""}`} aria-hidden="true" />
          </>
        )}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ type: "spring", stiffness: 460, damping: 30 }}
            style={{ transformOrigin: align === "right" ? "top right" : "top left" }}
            className={`absolute z-50 mt-1.5 overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-xl ${align === "right" ? "right-0" : "left-0"} ${listClassName}`}
          >
            {searchable && (
              <div className="flex items-center gap-2 border-b border-[var(--border)] px-3 py-2">
                <Search className="h-3.5 w-3.5 shrink-0 text-zinc-400" aria-hidden="true" />
                <input
                  ref={search}
                  value={q}
                  onChange={(e) => {
                    setQ(e.target.value);
                    setActive(0);
                  }}
                  placeholder="Search"
                  aria-label={`Search ${ariaLabel}`}
                  className="w-full bg-transparent text-xs text-[var(--foreground)] outline-none placeholder:text-zinc-400"
                />
              </div>
            )}
            <ul role="listbox" aria-label={ariaLabel} className="max-h-72 overflow-y-auto p-1">
              {shown.length === 0 && <li className="px-3 py-2 text-xs text-zinc-400">Nothing matches</li>}
              {shown.map((o, i) => (
                <li key={o.value} role="option" aria-selected={o.value === value}>
                  <button
                    type="button"
                    onClick={() => pick(o.value)}
                    onMouseEnter={() => setActive(i)}
                    className={`flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left text-xs transition-colors ${i === active ? "bg-[var(--pill-bg)]" : ""} ${o.value === value ? "font-bold text-[var(--accent)]" : "text-[var(--foreground)]"}`}
                  >
                    <span className="truncate">{o.label}</span>
                    {o.hint ? <span className="shrink-0 text-[11px] text-zinc-400">{o.hint}</span> : null}
                    {o.value === value ? <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" /> : null}
                  </button>
                </li>
              ))}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
