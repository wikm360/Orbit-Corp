import { useCallback, useLayoutEffect, useRef, type RefObject } from "react";

import type { ChatMessage } from "../types";

interface Flight {
  text: string;
  /** Where the text was typed (the composer's text box), in viewport coordinates. */
  from: DOMRect;
  expiresAt: number;
}

const DURATION_MS = 560;
const GIVE_UP_MS = 4000;

function prefersReducedMotion() {
  return typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Send animation: the typed text squeezes together like a drop, lifts out of the composer and lands — and opens up —
 * exactly where the real message bubble sits. The real bubble is hidden until the landing, and the flying copy is a
 * clone of it, so the end state is pixel-identical (no swap flicker).
 *
 * `launch(text, rect)` is called right before the message is sent; the effect picks the new user message up once it
 * renders. If it never shows up (send blocked), the pending flight simply expires.
 */
export function useSendFlight(messages: ChatMessage[], scrollAreaRef: RefObject<HTMLElement | null>) {
  const pending = useRef<Flight | null>(null);

  const launch = useCallback((text: string, from: DOMRect | null | undefined) => {
    if (!from || prefersReducedMotion()) return;
    pending.current = { text: text.trim(), from, expiresAt: performance.now() + GIVE_UP_MS };
  }, []);

  useLayoutEffect(() => {
    const flight = pending.current;
    if (!flight) return;
    if (performance.now() > flight.expiresAt) {
      pending.current = null;
      return;
    }
    const last = [...messages].reverse().find((message) => message.sender_type === "user");
    if (!last || last.content.trim() !== flight.text) return;
    const bubble = scrollAreaRef.current?.querySelector<HTMLElement>(`[data-user-bubble][data-message-id="${CSS.escape(last.id)}"]`);
    if (!bubble) return;

    pending.current = null;
    bubble.style.visibility = "hidden"; // before the first paint: no flash of the final bubble
    const reveal = () => { bubble.style.visibility = ""; };
    const safety = window.setTimeout(reveal, DURATION_MS + 700);

    // Let layout settle and keep the new message in view first, so the target we measure is where it really lands.
    requestAnimationFrame(() => {
      const area = scrollAreaRef.current;
      area?.scrollTo({ top: area.scrollHeight });
      requestAnimationFrame(() => {
        try {
          const to = bubble.getBoundingClientRect();
          if (!to.width || !to.height) { reveal(); return; }
          const ghost = bubble.cloneNode(true) as HTMLElement;
          ghost.removeAttribute("data-user-bubble");
          ghost.removeAttribute("data-message-id");
          ghost.setAttribute("aria-hidden", "true");
          Object.assign(ghost.style, {
            position: "fixed", left: `${to.left}px`, top: `${to.top}px`, width: `${to.width}px`, height: `${to.height}px`,
            maxWidth: "none", margin: "0", zIndex: "90", pointerEvents: "none", visibility: "visible",
            transformOrigin: "100% 50%", willChange: "transform",
          });
          document.body.appendChild(ghost);

          // Start where the text was typed (right edge: RTL), vertically centred on the composer.
          const dx = flight.from.right - 14 - to.right;
          const dy = flight.from.top + flight.from.height / 2 - (to.top + to.height / 2);
          const settled = getComputedStyle(bubble).backgroundColor;
          const at = (x: number, y: number, sx: number, sy: number) => `translate(${x}px, ${y}px) scale(${sx}, ${sy})`;
          const animation = ghost.animate(
            [
              { offset: 0, transform: at(dx, dy, 1, 1), backgroundColor: "var(--bg-panel-solid)", boxShadow: "inset 0 0 0 1px var(--border-soft)", easing: "cubic-bezier(.3,0,.2,1)" },
              { offset: 0.2, transform: at(dx, dy, 0.93, 0.8), easing: "cubic-bezier(.3,0,.2,1)" }, // the squeeze
              { offset: 0.5, transform: at(dx * 0.45, dy * 0.45, 0.9, 1.08), backgroundColor: settled, easing: "cubic-bezier(.3,0,.2,1)" }, // lifting, stretched
              { offset: 0.84, transform: at(0, 0, 1.04, 0.94), boxShadow: "inset 0 0 0 1px transparent", easing: "cubic-bezier(.3,0,.2,1)" }, // landing
              { offset: 1, transform: at(0, 0, 1, 1), backgroundColor: settled, boxShadow: "inset 0 0 0 1px transparent" },
            ],
            { duration: DURATION_MS, fill: "both" },
          );
          const done = () => { window.clearTimeout(safety); reveal(); ghost.remove(); };
          animation.onfinish = done;
          animation.oncancel = done;
        } catch {
          reveal();
        }
      });
    });
  }, [messages, scrollAreaRef]);

  return launch;
}
