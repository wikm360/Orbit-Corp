"use client";

import { useEffect, useRef } from "react";

import { useEffects } from "@/shared/lib/uiEffects";

const textTargets = "input:not([type='button']):not([type='submit']):not([type='checkbox']):not([type='radio']), textarea, [contenteditable='true']";
const interactiveTargets = "a, button, [role='button'], [role='link'], [data-cursor='interactive']";

/** Global cursor that follows the browser's accelerated pointer coordinates without added lag. */
export function InteractiveFluidCursor() {
  const cursorRef = useRef<HTMLDivElement>(null);
  const { cursor: enabled } = useEffects();

  useEffect(() => {
    const cursor = cursorRef.current;
    if (!cursor || !enabled) return;

    const finePointerQuery = window.matchMedia("(hover: hover) and (pointer: fine)");
    const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let activeCleanup = () => {};

    const activate = () => {
      if (!finePointerQuery.matches || reducedMotionQuery.matches) return () => {};

      // Plain pointer coordinates, no prediction: predicted points overshoot and snap back, which reads as jitter.
      let visible = false;
      const onPointerMove = (event: PointerEvent) => {
        if (event.pointerType === "touch") return;
        cursor.style.transform = `translate3d(${event.clientX}px, ${event.clientY}px, 0) translate(-50%, -50%)`;
        if (!visible) {
          visible = true;
          cursor.classList.add("is-visible");
        }
      };

      const onPointerOver = (event: PointerEvent) => {
        const target = event.target;
        if (!(target instanceof Element)) return;
        const isTextTarget = Boolean(target.closest(textTargets));
        cursor.classList.toggle("is-text", isTextTarget);
        cursor.classList.toggle("is-interactive", !isTextTarget && Boolean(target.closest(interactiveTargets)));
      };

      const onPointerOut = (event: PointerEvent) => {
        const target = event.target;
        const nextTarget = event.relatedTarget;
        if (!(target instanceof Element)) return;

        const previousInteractive = target.closest(interactiveTargets);
        const nextInteractive = nextTarget instanceof Element ? nextTarget.closest(interactiveTargets) : null;
        const previousTextTarget = target.closest(textTargets);
        const nextTextTarget = nextTarget instanceof Element ? nextTarget.closest(textTargets) : null;
        if (previousInteractive && previousInteractive === nextInteractive) return;
        if (previousTextTarget && previousTextTarget === nextTextTarget) return;
        cursor.classList.remove("is-interactive", "is-text");
      };

      const onPointerDown = (event: PointerEvent) => {
        if (event.pointerType !== "touch" && !cursor.classList.contains("is-text")) {
          cursor.classList.add("is-pressed");
        }
      };
      const onPointerUp = () => cursor.classList.remove("is-pressed");
      const onPointerLeave = () => {
        visible = false;
        cursor.classList.remove("is-visible", "is-interactive", "is-text", "is-pressed");
      };

      document.documentElement.classList.add("hp-custom-cursor-enabled");
      window.addEventListener("pointermove", onPointerMove, { passive: true });
      window.addEventListener("pointerover", onPointerOver, { passive: true });
      window.addEventListener("pointerout", onPointerOut, { passive: true });
      window.addEventListener("pointerdown", onPointerDown, { passive: true });
      window.addEventListener("pointerup", onPointerUp, { passive: true });
      window.addEventListener("pointercancel", onPointerUp, { passive: true });
      window.addEventListener("pointerleave", onPointerLeave, { passive: true });
      window.addEventListener("blur", onPointerLeave);

      return () => {
        window.removeEventListener("pointermove", onPointerMove);
        window.removeEventListener("pointerover", onPointerOver);
        window.removeEventListener("pointerout", onPointerOut);
        window.removeEventListener("pointerdown", onPointerDown);
        window.removeEventListener("pointerup", onPointerUp);
        window.removeEventListener("pointercancel", onPointerUp);
        window.removeEventListener("pointerleave", onPointerLeave);
        window.removeEventListener("blur", onPointerLeave);
        cursor.classList.remove("is-visible", "is-interactive", "is-text", "is-pressed");
        document.documentElement.classList.remove("hp-custom-cursor-enabled");
      };
    };

    const refresh = () => {
      activeCleanup();
      activeCleanup = activate();
    };
    activeCleanup = activate();
    finePointerQuery.addEventListener("change", refresh);
    reducedMotionQuery.addEventListener("change", refresh);

    return () => {
      finePointerQuery.removeEventListener("change", refresh);
      reducedMotionQuery.removeEventListener("change", refresh);
      activeCleanup();
    };
  }, [enabled]);

  return <div ref={cursorRef} className="hp-custom-cursor" aria-hidden="true" />;
}
