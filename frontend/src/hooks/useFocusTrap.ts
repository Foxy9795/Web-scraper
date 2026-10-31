import { useEffect, type RefObject } from "react";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Keeps keyboard focus inside a dialog while it is open: focus moves in on open, Tab and Shift+Tab cycle within it, and focus returns to the element that opened it on close. */
export function useFocusTrap(ref: RefObject<HTMLElement | null>, active: boolean): void {
  useEffect(() => {
    const box = ref.current;
    if (!active || !box) return;
    const before = document.activeElement as HTMLElement | null;
    const items = () => [...box.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.offsetParent !== null || el === document.activeElement);
    (items()[0] ?? box).focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const list = items();
      if (!list.length) {
        e.preventDefault();
        return;
      }
      const first = list[0];
      const last = list[list.length - 1];
      const now = document.activeElement as HTMLElement | null;
      if (!box.contains(now)) {
        e.preventDefault();
        first.focus();
      } else if (e.shiftKey && now === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && now === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      // the opener may have been re-rendered while the dialog was open: find its replacement by label, text or id
      const label = before?.getAttribute?.("aria-label");
      const text = before?.textContent?.trim();
      const id = before?.id;
      requestAnimationFrame(() => {
        if (before?.isConnected) { before.focus(); return; }
        let target: HTMLElement | null = id ? document.getElementById(id) : null;
        if (!target && label) target = document.querySelector<HTMLElement>(`[aria-label="${CSS.escape(label)}"]`);
        if (!target && text) target = [...document.querySelectorAll<HTMLElement>("button, a[href]")].find((el) => el.textContent?.trim() === text) ?? null;
        target?.focus?.();
      });
    };
  }, [ref, active]);
}
