/**
 * Origin-aware pop-up animations inspired by Apple iOS & macOS fluid sheets.
 * When opening from a tap/click, the modal subtly scales into place with Apple spring physics.
 * When dismissing, it glides out gracefully with Apple's standard dismiss curve without distorting.
 */
let last: { x: number; y: number; at: number } | null = null;
let lastPointerAt = 0;

if (typeof window !== "undefined") {
  window.addEventListener(
    "pointerdown",
    (e) => {
      const t = e.target as Element | null;
      if (t && t.closest && t.closest('[class*="fixed inset-0"], [role="dialog"]')) return;
      last = { x: e.clientX, y: e.clientY, at: Date.now() };
      lastPointerAt = Date.now();
    },
    true,
  );
  // a press made with the keyboard (Enter / Space on a button) or by a script has no pointer: its origin is the middle of the pressed element
  window.addEventListener(
    "click",
    (e) => {
      const t = e.target as Element | null;
      if (!t || !t.getBoundingClientRect || Date.now() - lastPointerAt < 800) return;
      if (t.closest && t.closest('[class*="fixed inset-0"], [role="dialog"]')) return;
      const r = t.getBoundingClientRect();
      last = { x: r.left + r.width / 2, y: r.top + r.height / 2, at: Date.now() };
    },
    true,
  );
}

type Pose = { opacity: number; scale: number; x: number; y: number; transition?: Record<string, unknown> };

// Apple iOS/macOS fluid sheet spring and dismissal curve
const OPEN = { type: "spring", stiffness: 340, damping: 28, mass: 0.8 };
const CLOSE = { duration: 0.22, ease: [0.32, 0.72, 0, 1] };

export function popProps(): { initial: Pose; animate: Pose; exit: Pose } {
  const rest: Pose = { opacity: 1, scale: 1, x: 0, y: 0, transition: OPEN };
  const dismiss: Pose = { opacity: 0, scale: 0.95, x: 0, y: 8, transition: CLOSE };

  if (typeof window === "undefined" || !last || Date.now() - last.at > 60_000) {
    const soft: Pose = { opacity: 0, scale: 0.95, x: 0, y: 10 };
    return { initial: soft, animate: rest, exit: dismiss };
  }

  // Subtle directional origin bias (max 40px) so the sheet feels connected to the tap without extreme distortion
  const maxOffset = 40;
  const rawX = (last.x - window.innerWidth / 2) * 0.08;
  const rawY = (last.y - window.innerHeight / 2) * 0.08;
  const clampX = Math.max(-maxOffset, Math.min(maxOffset, rawX));
  const clampY = Math.max(-maxOffset, Math.min(maxOffset, rawY));

  const from: Pose = {
    opacity: 0,
    scale: 0.94,
    x: clampX,
    y: clampY,
  };

  return { initial: from, animate: rest, exit: dismiss };
}
