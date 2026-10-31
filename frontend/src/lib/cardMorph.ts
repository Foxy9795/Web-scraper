/**
 * Catalog card <-> product page motion, done by hand with the Web Animations API (works in every browser, does not depend on the page being ready in
 * the same commit as the click).
 *
 *  - Opening: the card remembers where its picture box and its price were on screen and where it was clicked. The product page's picture box grows
 *    out of that place from the card's nearest corner (a card on the right grows from its right edge, so it never runs off screen), the price card
 *    travels in from the card's price, a soft ring ripples out from the click, and the rest of the details rise into place.
 *  - Closing: the same motion backwards before the page is left: the picture shrinks back into its card with Apple OS fluid physics while the details fade.
 */
type Rect = { left: number; top: number; width: number; height: number };
type Remembered = { id: number; box: Rect; price: Rect | null; click: { x: number; y: number }; at: number };

let pending: Remembered | null = null;
const lastById = new Map<number, Remembered>();

const toRect = (el: Element | null | undefined): Rect | null => {
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return r.width < 8 || r.height < 8 ? null : { left: r.left, top: r.top, width: r.width, height: r.height };
};

export function rememberCard(id: number, pod: Element | null, priceEl?: Element | null, ev?: { clientX: number; clientY: number }): void {
  const box = toRect(pod);
  if (!box) return;
  const price = toRect(priceEl);
  const click = ev ? { x: ev.clientX, y: ev.clientY } : { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  pending = { id, box, price, click, at: Date.now() };
  lastById.set(id, pending);
}

/** The remembered card for this product (once, and only if the click was a moment ago), else null. */
export function takeCardMorph(id: number): Remembered | null {
  const p = pending;
  pending = null;
  return p && p.id === id && Date.now() - p.at < 8000 ? p : null;
}

/** Where this product's card was when it was opened (kept so the page can shrink back into it), else null. */
export function cardRectFor(id: number): Remembered | null {
  return lastById.get(id) ?? null;
}

import { spring } from "./spring";

// Real spring physics (a damped spring sampled into an easing): the picture grows past its place by a hair and settles, as an iOS view does; the exit settles without a bounce.
const OPEN_BOX = spring(0.5, 0.8);
const OPEN_PRICE = spring(0.54, 0.82);
const OPEN_SOFT = spring(0.46, 0.9);
const EXIT_SPRING = spring(0.4, 0.95);
const EASE_OPEN = "cubic-bezier(0.16, 1, 0.3, 1)"; // ripple only
const EASE_EXIT = "cubic-bezier(0.32, 0.72, 0, 1)"; // Apple fluid sheet dismiss
const reduced = () => typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Transform that places `box` exactly over `target`, anchored at the corner nearest the screen edge the card sits on. */
function overlay(box: HTMLElement, target: Rect): { from: string; origin: string } | null {
  const r = box.getBoundingClientRect();
  if (r.width < 8) return null;
  const s = target.width / r.width;
  const right = target.left + target.width / 2 > window.innerWidth / 2;
  const dx = right ? target.left + target.width - r.right : target.left - r.left;
  const dy = target.top - r.top;
  return { from: `translate3d(${dx}px, ${dy}px, 0) scale(${s})`, origin: right ? "100% 0" : "0 0" };
}

function ripple(x: number, y: number): void {
  const d = document.createElement("div");
  const size = 360;
  Object.assign(d.style, {
    position: "fixed",
    left: `${x - size / 2}px`,
    top: `${y - size / 2}px`,
    width: `${size}px`,
    height: `${size}px`,
    borderRadius: "50%",
    pointerEvents: "none",
    zIndex: "35",
    border: "2px solid var(--accent, #8aa8d6)",
    opacity: "0",
    willChange: "transform, opacity",
    backfaceVisibility: "hidden",
  } as Partial<CSSStyleDeclaration>);
  document.body.appendChild(d);
  const a = d.animate(
    [
      { transform: "translate3d(0, 0, 0) scale(0.05)", opacity: 0.4 },
      { transform: "translate3d(0, 0, 0) scale(1.6)", opacity: 0 },
    ],
    { duration: 520, easing: EASE_OPEN },
  );
  a.onfinish = a.oncancel = () => d.remove();
}

/** While the page moves, blurred glass panels are drawn flat: re-blurring the layers behind a moving element on every frame is what makes it lag. */
function motionOn(ms: number): void {
  const root = document.documentElement;
  root.classList.add("ph-animating");
  window.setTimeout(() => root.classList.remove("ph-animating"), ms);
}

/** Opening: grows `box` out of the card, flies `price` in from the card's price, raises `column` into place. */
export function playCardMorph(m: Remembered, box: HTMLElement | null, column: HTMLElement | null, price: HTMLElement | null): void {
  if (reduced()) return;
  motionOn(800);
  ripple(m.click.x, m.click.y);
  if (box) {
    const o = overlay(box, m.box);
    if (o) {
      const prevZ = box.style.zIndex;
      box.style.zIndex = "40";
      box.style.transformOrigin = o.origin;
      box.style.willChange = "transform, opacity";
      (box.style as any).backfaceVisibility = "hidden";
      const a = box.animate(
        [{ transform: o.from }, { transform: "translate3d(0, 0, 0) scale(1)" }],
        { duration: OPEN_BOX.duration, easing: OPEN_BOX.easing },
      );
      a.onfinish = a.oncancel = () => {
        box.style.zIndex = prevZ;
        box.style.transformOrigin = "";
        box.style.willChange = "";
      };
    }
  }
  if (price && m.price) {
    const r = price.getBoundingClientRect();
    if (r.width > 8) {
      const s = Math.max(0.25, m.price.width / r.width);
      const dx = m.price.left - r.left;
      const dy = m.price.top - r.top;
      price.style.transformOrigin = "0 0";
      price.style.willChange = "transform, opacity";
      const a = price.animate(
        [
          { transform: `translate3d(${dx}px, ${dy}px, 0) scale(${s})`, opacity: 0 },
          { transform: `translate3d(${dx * 0.3}px, ${dy * 0.3}px, 0) scale(${s + (1 - s) * 0.5})`, opacity: 0.95, offset: 0.35 },
          { transform: "translate3d(0, 0, 0) scale(1)", opacity: 1 },
        ],
        { duration: OPEN_PRICE.duration, delay: 60, easing: OPEN_PRICE.easing, fill: "backwards" },
      );
      a.onfinish = a.oncancel = () => {
        price.style.transformOrigin = "";
        price.style.willChange = "";
      };
    }
  }
  if (column) {
    column.style.willChange = "transform, opacity";
    const a = column.animate(
      [
        { opacity: 0, transform: "translate3d(0, 0, 0)" },
        { opacity: 1, transform: "translate3d(0, 0, 0)" },
      ],
      { duration: OPEN_SOFT.duration, delay: 100, easing: OPEN_SOFT.easing, fill: "backwards" },
    );
    a.onfinish = a.oncancel = () => {
      column.style.willChange = "";
    };
  }
  // stage elements rise softly behind the hero in a staggered cascade
  stageElements().forEach((el, i) => {
    el.style.willChange = "transform, opacity";
    const a = el.animate(
      [
        { opacity: 0, transform: "translate3d(0, 0, 0)" },
        { opacity: 1, transform: "translate3d(0, 0, 0)" },
      ],
      { duration: OPEN_SOFT.duration, delay: 120 + Math.min(i, 5) * 40, easing: OPEN_SOFT.easing, fill: "backwards" },
    );
    a.onfinish = a.oncancel = () => {
      el.style.willChange = "";
    };
  });
}

/** The page's own parts, in reading order: the thumbnail strip and every section marked data-stage. */
function stageElements(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>("[data-stage-thumbs], [data-stage]"));
}

/**
 * Closing: the whole page leaves with Apple OS fluid responsiveness.
 * Stage parts fade and slide softly down while the picture shrinks seamlessly into its catalog card.
 */
export function playCardExit(id: number, box: HTMLElement | null, column: HTMLElement | null, done: () => void): void {
  const block = (e: Event) => e.preventDefault();
  const blockKey = (e: KeyboardEvent) => {
    if ([" ", "PageDown", "PageUp", "ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) e.preventDefault();
  };
  const unlock = () => {
    window.removeEventListener("wheel", block);
    window.removeEventListener("touchmove", block);
    window.removeEventListener("keydown", blockKey);
  };
  const finishOnce = (() => {
    let called = false;
    return () => {
      if (called) return;
      called = true;
      window.setTimeout(unlock, 350);
      done();
    };
  })();

  if (reduced() || !box) {
    finishOnce();
    return;
  }

  const m = cardRectFor(id);
  const r = box.getBoundingClientRect();
  const isBoxVisible = r.width >= 8 && r.height >= 8 && r.bottom > 40 && r.top < window.innerHeight - 40;

  // Fallback for direct URL entries or when the hero image has scrolled out of view:
  // Graceful Apple sheet dismiss without forced scrolling or morphing an off-screen box
  if (!m || !isBoxVisible) {
    const fade = (el: HTMLElement) =>
      el.animate(
        [
          { opacity: 1, transform: "translate3d(0, 0, 0)" },
          { opacity: 0, transform: "translate3d(0, 0, 0)" },
        ],
        { duration: 200, easing: EASE_EXIT, fill: "forwards" },
      );
    if (column) fade(column);
    stageElements().forEach((el) => fade(el));
    fade(box);
    window.setTimeout(finishOnce, 160);
    return;
  }

  // Prevent scroll jitter during card flight
  window.addEventListener("wheel", block, { passive: false });
  window.addEventListener("touchmove", block, { passive: false });
  window.addEventListener("keydown", blockKey);
  motionOn(600);

  // Centre on centre with the smaller of the two scale factors: the shrinking picture never ends larger than its card (an overhang was the picture "a little above the
  // product" on the catalog) and the card's own picture is revealed exactly under it.
  const scaleTo = Math.min(m.box.width / r.width, m.box.height / r.height);
  const o = {
    from: `translate3d(${m.box.left + m.box.width / 2 - (r.left + r.width / 2)}px, ${m.box.top + m.box.height / 2 - (r.top + r.height / 2)}px, 0) scale(${scaleTo})`,
    origin: "50% 50%",
  };
  const DURATION = EXIT_SPRING.duration;

  try {
    // Avoid double fade-in when the catalog mounts: the target card is already positioned
    window.sessionStorage.setItem("pricehound_skip_entrance", "1");
  } catch {
    /* ignore */
  }

  // Clone hero image to a fixed GPU compositor proxy layer
  const copy = box.cloneNode(true) as HTMLElement;
  Object.assign(copy.style, {
    position: "fixed",
    left: `${r.left}px`,
    top: `${r.top}px`,
    width: `${r.width}px`,
    height: `${r.height}px`,
    margin: "0",
    zIndex: "9999",
    pointerEvents: "none",
    transformOrigin: o.origin,
    willChange: "transform",
    backfaceVisibility: "hidden",
    WebkitBackfaceVisibility: "hidden",
    transition: "none",
  } as Partial<CSSStyleDeclaration>);
  copy.removeAttribute("data-hero-box");
  document.body.appendChild(copy);

  // Instantly hide original box so there is no duplicate during motion
  box.style.transition = "none";
  box.style.visibility = "hidden";
  box.style.opacity = "0";

  // The details came in from the right and the picture from the left: they leave the same way back, fading, over the time the picture takes to shrink
  if (column) {
    column.animate(
      [
        { opacity: 1, transform: "translate3d(0, 0, 0)" },
        { opacity: 0, transform: "translate3d(72px, 0, 0)" },
      ],
      { duration: DURATION, easing: EXIT_SPRING.easing, fill: "forwards" },
    );
  }
  // everything else on the page leaves with it, softly, in the same time
  stageElements().forEach((el, i) =>
    el.animate(
      [
        { opacity: 1, transform: "translate3d(0, 0, 0)" },
        { opacity: 0, transform: "translate3d(0, 0, 0)" },
      ],
      { duration: DURATION - 40, delay: Math.min(i, 4) * 14, easing: EASE_EXIT, fill: "forwards" },
    ),
  );

  // One continuous motion (no mid-flight cancel or re-aim)
  const shrink = copy.animate(
    [{ transform: "translate3d(0, 0, 0) scale(1)" }, { transform: o.from }],
    { duration: DURATION, easing: EXIT_SPRING.easing, fill: "forwards" },
  );

  // The card's own picture waits invisible under the copy as soon as the catalog has built it, and is shown the moment the copy is removed (no fade, no blink).
  let pod: HTMLElement | null = null;
  let cleaned = false;
  const watch = () => {
    if (cleaned) return;
    const card = document.querySelector<HTMLElement>(`[data-card-id="${id}"]`);
    const el = card ? (card.firstElementChild as HTMLElement | null) : null;
    if (el && !pod) {
      pod = el;
      pod.style.transition = "none";
      pod.style.opacity = "0";
    }
    window.requestAnimationFrame(watch);
  };
  window.requestAnimationFrame(watch);
  const cleanup = () => {
    if (cleaned) return;
    cleaned = true;
    if (pod) {
      pod.style.opacity = "";
      void getComputedStyle(pod).opacity;      // applied while the card's own opacity transition is still off
      pod.style.transition = "";
    }
    copy.remove();
    unlock();
  };

  shrink.onfinish = () => {
    // a slow catalog: the picture waits at the end of its motion, on the card's place, until the card exists (at most 1.2 s)
    const tStart = performance.now();
    const check = () => {
      if (cleaned) return;
      if (pod || performance.now() - tStart > 1200) cleanup();
      else window.requestAnimationFrame(check);
    };
    check();
  };
  shrink.oncancel = cleanup;
  window.setTimeout(cleanup, 2600);

  // Trigger navigation after the compositor has painted the first frames of the motion
  window.requestAnimationFrame(() =>
    window.requestAnimationFrame(() => {
      window.setTimeout(finishOnce, 50);
    }),
  );
}
