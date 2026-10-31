/**
 * Real spring physics for CSS / Web Animations: the motion of a damped spring, sampled into a `linear()` easing, so a move can overshoot a little and settle exactly like
 * an iOS view does. `response` is the time one swing takes (seconds), `damping` the damping ratio (1 = no overshoot, 0.8 = a small bounce).
 * The returned `duration` (ms) is when the spring has settled; pass both to `element.animate(keyframes, { duration, easing })`.
 */
export function spring(response = 0.5, damping = 0.82): { easing: string; duration: number } {
  const wn = (2 * Math.PI) / response;
  const z = Math.min(damping, 0.999);
  const wd = wn * Math.sqrt(1 - z * z);
  const at = (t: number) => 1 - Math.exp(-z * wn * t) * (Math.cos(wd * t) + ((z * wn) / wd) * Math.sin(wd * t));
  // the moment after which the spring stays within 0.2 % of its target
  let settle = response;
  for (let t = response; t < response * 8; t += 0.01) {
    if (Math.abs(at(t) - 1) < 0.002) {
      settle = t;
      break;
    }
  }
  const steps = Math.max(24, Math.round(settle * 90));
  const pts: string[] = [];
  for (let i = 0; i <= steps; i++) pts.push((i === steps ? 1 : at((settle * i) / steps)).toFixed(4));
  return { easing: `linear(${pts.join(", ")})`, duration: Math.round(settle * 1000) };
}

/** Spring settings (framer-motion) shared by the interface so every part moves with the same feel. */
export const SPRING_SOFT = { type: "spring", stiffness: 300, damping: 26, mass: 0.9 } as const;   // panels, tabs, list rows: a hair of overshoot
export const SPRING_SNAP = { type: "spring", stiffness: 520, damping: 34, mass: 0.8 } as const;   // small controls, pills: quick, settles at once
export const SPRING_SHEET = { type: "spring", stiffness: 260, damping: 28, mass: 1 } as const;    // pop-ups and sheets
