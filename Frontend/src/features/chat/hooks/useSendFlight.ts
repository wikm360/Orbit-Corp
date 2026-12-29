import { useCallback, useLayoutEffect, useRef, type RefObject } from "react";

import type { ChatMessage } from "../types";

interface Flight {
  text: string;
  /** Where the text was typed (the composer's text box), in viewport coordinates. */
  from: DOMRect;
  /** Where each attached file's card sat in the composer tray. */
  files: Map<string, DOMRect>;
  fileIds: string[];
  expiresAt: number;
}

const DURATION_MS = 560;
const GIVE_UP_MS = 4000;
const FILE_STAGGER_MS = 45;
const MAX_STAGGERED = 6;
const EASE = "cubic-bezier(.3,0,.2,1)";

function prefersReducedMotion() {
  return typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function matches(message: ChatMessage, flight: Flight) {
  const attached = new Set((message.attachments ?? []).map((item) => item.id));
  return message.content.trim() === flight.text && attached.size === flight.fileIds.length && flight.fileIds.every((id) => attached.has(id));
}

/** Hides `element`, flies a clone of it along `keyframes(to)` and reveals it on landing, so the end state is pixel-identical. */
function fly(element: HTMLElement, keyframes: (to: DOMRect) => Keyframe[], delay = 0, origin = "100% 50%") {
  const reveal = () => { element.style.visibility = ""; };
  try {
    const to = element.getBoundingClientRect();
    if (!to.width || !to.height) { reveal(); return; }
    const ghost = element.cloneNode(true) as HTMLElement;
    ghost.removeAttribute("data-user-bubble");
    ghost.removeAttribute("data-message-id");
    ghost.removeAttribute("data-attachment-id");
    ghost.setAttribute("aria-hidden", "true");
    Object.assign(ghost.style, {
      position: "fixed", left: `${to.left}px`, top: `${to.top}px`, width: `${to.width}px`, height: `${to.height}px`,
      maxWidth: "none", margin: "0", zIndex: "90", pointerEvents: "none", visibility: "visible",
      transformOrigin: origin, willChange: "transform",
    });
    document.body.appendChild(ghost);
    const animation = ghost.animate(keyframes(to), { duration: DURATION_MS, delay, fill: "both" });
    const safety = window.setTimeout(() => { reveal(); ghost.remove(); }, delay + DURATION_MS + 700);
    const done = () => { window.clearTimeout(safety); reveal(); ghost.remove(); };
    animation.onfinish = done;
    animation.oncancel = done;
  } catch {
    reveal();
  }
}

const at = (x: number, y: number, sx: number, sy: number) => `translate(${x}px, ${y}px) scale(${sx}, ${sy})`;

/**
 * Send animation: the typed text squeezes together like a drop, lifts out of the composer and lands — and opens up —
 * exactly where the real message bubble sits. Attached files leave their places in the composer tray and follow one
 * after another onto their cards above that bubble. The real elements stay hidden until their copies land.
 *
 * `launch(...)` is called right before the message is sent; the effect picks the new user message up once it renders.
 * If it never shows up (send blocked), the pending flight simply expires.
 */
export function useSendFlight(messages: ChatMessage[], scrollAreaRef: RefObject<HTMLElement | null>) {
  const pending = useRef<Flight | null>(null);

  const launch = useCallback((text: string, from: DOMRect | null | undefined, files: Map<string, DOMRect> = new Map(), fileIds: string[] = []) => {
    if (!from || prefersReducedMotion()) return;
    pending.current = { text: text.trim(), from, files, fileIds, expiresAt: performance.now() + GIVE_UP_MS };
  }, []);

  useLayoutEffect(() => {
    const flight = pending.current;
    if (!flight) return;
    if (performance.now() > flight.expiresAt) {
      pending.current = null;
      return;
    }
    const last = [...messages].reverse().find((message) => message.sender_type === "user");
    if (!last || !matches(last, flight)) return;
    const row = scrollAreaRef.current?.querySelector<HTMLElement>(`[data-user-message][data-message-id="${CSS.escape(last.id)}"]`);
    if (!row) return;
    const bubble = flight.text ? row.querySelector<HTMLElement>("[data-user-bubble]") : null;
    const cards = Array.from(row.querySelectorAll<HTMLElement>("[data-attachment-id]"))
      .filter((card) => flight.files.has(card.dataset.attachmentId!));
    if (!bubble && !cards.length) return;

    pending.current = null;
    // Before the first paint: no flash of the final message.
    for (const element of [bubble, ...cards]) if (element) element.style.visibility = "hidden";

    // Let layout settle and keep the new message in view first, so the targets we measure are where they really land.
    requestAnimationFrame(() => {
      const area = scrollAreaRef.current;
      area?.scrollTo({ top: area.scrollHeight });
      requestAnimationFrame(() => {
        if (bubble) {
          const settled = getComputedStyle(bubble).backgroundColor;
          fly(bubble, (to) => {
            // Start where the text was typed (right edge: RTL), vertically centred on the composer.
            const dx = flight.from.right - 14 - to.right;
            const dy = flight.from.top + flight.from.height / 2 - (to.top + to.height / 2);
            return [
              { offset: 0, transform: at(dx, dy, 1, 1), backgroundColor: "var(--bg-panel-solid)", boxShadow: "inset 0 0 0 1px var(--border-soft)", easing: EASE },
              { offset: 0.2, transform: at(dx, dy, 0.93, 0.8), easing: EASE }, // the squeeze
              { offset: 0.5, transform: at(dx * 0.45, dy * 0.45, 0.9, 1.08), backgroundColor: settled, easing: EASE }, // lifting, stretched
              { offset: 0.84, transform: at(0, 0, 1.04, 0.94), boxShadow: "inset 0 0 0 1px transparent", easing: EASE }, // landing
              { offset: 1, transform: at(0, 0, 1, 1), backgroundColor: settled, boxShadow: "inset 0 0 0 1px transparent" },
            ];
          });
        }
        cards.forEach((card, index) => {
          const from = flight.files.get(card.dataset.attachmentId!)!;
          fly(card, (to) => {
            const dx = from.left - to.left;
            const dy = from.top - to.top;
            const sx = from.width / to.width;
            const sy = from.height / to.height;
            return [
              { offset: 0, transform: at(dx, dy, sx, sy), easing: EASE },
              { offset: 0.2, transform: at(dx, dy, sx * 0.93, sy * 0.86), easing: EASE },
              { offset: 0.5, transform: at(dx * 0.45, dy * 0.45, 0.94, 1.06), easing: EASE },
              { offset: 0.84, transform: at(0, 0, 1.03, 0.95), easing: EASE },
              { offset: 1, transform: at(0, 0, 1, 1) },
            ];
          }, Math.min(index, MAX_STAGGERED) * FILE_STAGGER_MS, "0 0");
        });
      });
    });
  }, [messages, scrollAreaRef]);

  return launch;
}
