"use client";

import { useEffect, useRef } from "react";

import { useMediaQuery } from "@/shared/hooks/useMediaQuery";
import { useEffects } from "@/shared/lib/uiEffects";

/**
 * Interactive Dot Grid background (madeforaward.com/ui/backgrounds/interactive-dot-grid).
 *
 * A calm grid of dots that wakes up around the pointer — swelling, taking the
 * accent colour and shying away from it — then springs back into line as it
 * passes. A click sends a ripple ring outward through the grid. Every dot is a
 * small damped spring on one 2D canvas. It sleeps when nothing moves, keeps
 * only the glow under `prefers-reduced-motion`, and needs no dependencies.
 */

interface DotGridProps {
  /** Distance between dots, in px. */
  gap?: number;
  /** Dot radius at rest, in px. */
  dotSize?: number;
  /** How far the pointer reaches, in px. */
  radius?: number;
  /** How far dots shy away, in px. */
  push?: number;
  /** Dots at rest. Defaults to the palette's subtle divider colour. */
  color?: string;
  /** Dots near the pointer. Defaults to the palette's accent colour. */
  activeColor?: string;
  /** Behind the dots. Defaults to transparent so the page background shows. */
  background?: string;
  className?: string;
  children?: React.ReactNode;
}

const DEFAULT_GAP = 26;
const DEFAULT_DOT_SIZE = 1.4;
const DEFAULT_RADIUS = 140;
const DEFAULT_PUSH = 14;

const RIPPLE_SPEED = 620; // px/s — outward ring expansion.
const RIPPLE_BAND = 70; // px — width of the ring that displaces dots.
const RIPPLE_TINT = 0.9; // Strength of the accent glow on the ring.
const RIPPLE_MAX = 4; // Concurrent ripples kept alive.

const STIFFNESS = 170; // Spring constant towards the dot's rest offset.
const DAMPING = 20; // Velocity damping — slightly under critical for a soft bounce.
const SETTLE_EPSILON = 0.04; // px & px/s below which the grid counts as asleep.
const MAX_DPR = 2;
/** Phone/tablet-sized screens (same cut-off as the mobile drawer): dots stay, but no pointer reaction or ripples. */
const STATIC_GRID_QUERY = "(max-width: 1023px)";

/** Fields of one dot, stored in parallel arrays for cache-friendly updates. */
interface Grid {
  restX: Float32Array;
  restY: Float32Array;
  offsetX: Float32Array;
  offsetY: Float32Array;
  velocityX: Float32Array;
  velocityY: Float32Array;
  count: number;
  cols: number;
  rows: number;
}

interface Ripple {
  x: number;
  y: number;
  startedAt: number;
}

function readPalette(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

export function InteractiveDotGrid({
  gap = DEFAULT_GAP,
  dotSize = DEFAULT_DOT_SIZE,
  radius = DEFAULT_RADIUS,
  push = DEFAULT_PUSH,
  color,
  activeColor,
  background,
  className,
  children,
}: DotGridProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const { grid: enabled } = useEffects();
  const isStatic = useMediaQuery(STATIC_GRID_QUERY);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let restColor = color ?? readPalette("--grid-dot", "rgba(255, 255, 255, 0.07)");
    let hotColor = activeColor ?? readPalette("--accent", "#2eacaa");
    const fillColor = background ?? "transparent";

    const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pointer = { x: -1e5, y: -1e5, inside: false };
    let grid: Grid = { restX: new Float32Array(0), restY: new Float32Array(0), offsetX: new Float32Array(0), offsetY: new Float32Array(0), velocityX: new Float32Array(0), velocityY: new Float32Array(0), count: 0, cols: 0, rows: 0 };
    let staticPath: Path2D | null = null;
    let ripples: Ripple[] = [];
    let frameId = 0;
    let lastTime = 0;
    let running = false;
    let cssWidth = 0;
    let cssHeight = 0;

    const buildGrid = () => {
      // Dots start slightly outside the viewport so the grid has no visible seam.
      const cols = Math.ceil(cssWidth / gap) + 2;
      const rows = Math.ceil(cssHeight / gap) + 2;
      const count = cols * rows;
      const restX = new Float32Array(count);
      const restY = new Float32Array(count);
      let index = 0;
      for (let row = 0; row < rows; row += 1) {
        for (let col = 0; col < cols; col += 1) {
          restX[index] = col * gap - gap / 2;
          restY[index] = row * gap - gap / 2;
          index += 1;
        }
      }
      grid = { restX, restY, offsetX: new Float32Array(count), offsetY: new Float32Array(count), velocityX: new Float32Array(count), velocityY: new Float32Array(count), count, cols, rows };
      staticPath = new Path2D();
      for (let dot = 0; dot < count; dot += 1) {
        const x = restX[dot]!;
        const y = restY[dot]!;
        staticPath.moveTo(x + dotSize, y);
        staticPath.arc(x, y, dotSize, 0, Math.PI * 2);
      }
    };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      cssWidth = window.innerWidth;
      cssHeight = window.innerHeight;
      canvas.width = Math.max(1, Math.round(cssWidth * dpr));
      canvas.height = Math.max(1, Math.round(cssHeight * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      buildGrid();
      // Paint synchronously so the grid is visible before the first rAF frame.
      draw(performance.now());
      wake();
    };

    /** Influence of the pointer on one dot: 0 at the reach edge, 1 at the pointer. */
    const pointerInfluence = (x: number, y: number): number => {
      if (!pointer.inside) return 0;
      const dx = x - pointer.x;
      const dy = y - pointer.y;
      const distance = Math.sqrt(dx * dx + dy * dy);
      if (distance >= radius) return 0;
      const falloff = 1 - distance / radius;
      return falloff * falloff * (3 - 2 * falloff); // smoothstep for a soft edge.
    };

    /** Ripple displacement/glow for one dot; 0 when the ring is elsewhere. */
    const rippleEnergy = (x: number, y: number, now: number): number => {
      let energy = 0;
      for (let r = 0; r < ripples.length; r += 1) {
        const ripple = ripples[r]!;
        const ringRadius = (now - ripple.startedAt) * RIPPLE_SPEED;
        const dx = x - ripple.x;
        const dy = y - ripple.y;
        const distance = Math.sqrt(dx * dx + dy * dy);
        const band = Math.abs(distance - ringRadius);
        if (band < RIPPLE_BAND) {
          const falloff = 1 - band / RIPPLE_BAND;
          energy = Math.max(energy, falloff * falloff);
        }
      }
      return energy;
    };

    const pruneRipples = (now: number) => {
      const diagonal = Math.sqrt(cssWidth * cssWidth + cssHeight * cssHeight);
      ripples = ripples.filter((ripple) => (now - ripple.startedAt) * RIPPLE_SPEED < diagonal + RIPPLE_BAND);
    };

    const draw = (now: number) => {
      ctx.clearRect(0, 0, cssWidth, cssHeight);
      if (fillColor !== "transparent") {
        ctx.fillStyle = fillColor;
        ctx.fillRect(0, 0, cssWidth, cssHeight);
      }
      ctx.fillStyle = restColor;
      if (staticPath) ctx.fill(staticPath);

      // Only dots with energy are repainted individually; the rest stay in the batched path.
      for (let dot = 0; dot < grid.count; dot += 1) {
        const restX = grid.restX[dot]!;
        const restY = grid.restY[dot]!;
        const x = restX + grid.offsetX[dot]!;
        const y = restY + grid.offsetY[dot]!;
        const proximity = pointerInfluence(restX, restY);
        const ring = reducedMotionQuery.matches ? 0 : rippleEnergy(restX, restY, now);
        const energy = Math.max(proximity, ring * RIPPLE_TINT);
        if (energy <= 0 && grid.offsetX[dot] === 0 && grid.offsetY[dot] === 0) continue;
        const size = dotSize + energy * (dotSize * 1.6 + 0.4);
        ctx.beginPath();
        ctx.arc(x, y, size, 0, Math.PI * 2);
        ctx.fillStyle = restColor;
        ctx.fill();
        if (energy > 0) {
          ctx.globalAlpha = Math.min(1, energy);
          ctx.fillStyle = hotColor;
          ctx.beginPath();
          ctx.arc(x, y, size, 0, Math.PI * 2);
          ctx.fill();
          ctx.globalAlpha = 1;
        }
      }
    };

    /** One physics step; returns true while any dot still carries energy. */
    const step = (dt: number, now: number): boolean => {
      let awake = false;
      for (let dot = 0; dot < grid.count; dot += 1) {
        const restX = grid.restX[dot]!;
        const restY = grid.restY[dot]!;
        let targetX = 0;
        let targetY = 0;
        const proximity = pointerInfluence(restX, restY);
        if (proximity > 0) {
          // Shy away from the pointer, proportionally to how close it is.
          const dx = restX - pointer.x;
          const dy = restY - pointer.y;
          const distance = Math.sqrt(dx * dx + dy * dy) || 1;
          targetX = (dx / distance) * push * proximity;
          targetY = (dy / distance) * push * proximity;
        }
        const ring = rippleEnergy(restX, restY, now);
        if (ring > 0) {
          let dx = 0;
          let dy = 0;
          // Push outward from the nearest ring still alive.
          let best = -1;
          let bestEnergy = 0;
          for (let r = 0; r < ripples.length; r += 1) {
            const ripple = ripples[r]!;
            const ddx = restX - ripple.x;
            const ddy = restY - ripple.y;
            const distance = Math.sqrt(ddx * ddx + ddy * ddy);
            const band = Math.abs(distance - (now - ripple.startedAt) * RIPPLE_SPEED);
            if (band < RIPPLE_BAND) {
              const falloff = 1 - band / RIPPLE_BAND;
              if (falloff * falloff > bestEnergy) {
                bestEnergy = falloff * falloff;
                best = r;
                dx = ddx;
                dy = ddy;
              }
            }
          }
          if (best >= 0) {
            const distance = Math.sqrt(dx * dx + dy * dy) || 1;
            targetX += (dx / distance) * push * 1.4 * bestEnergy;
            targetY += (dy / distance) * push * 1.4 * bestEnergy;
          }
        }
        const ox = grid.offsetX[dot]!;
        const oy = grid.offsetY[dot]!;
        const vx = grid.velocityX[dot]!;
        const vy = grid.velocityY[dot]!;
        const ax = (targetX - ox) * STIFFNESS - vx * DAMPING;
        const ay = (targetY - oy) * STIFFNESS - vy * DAMPING;
        const nextVx = vx + ax * dt;
        const nextVy = vy + ay * dt;
        const nextOx = ox + nextVx * dt;
        const nextOy = oy + nextVy * dt;
        grid.velocityX[dot] = nextVx;
        grid.velocityY[dot] = nextVy;
        grid.offsetX[dot] = nextOx;
        grid.offsetY[dot] = nextOy;
        if (Math.abs(nextOx - targetX) > SETTLE_EPSILON || Math.abs(nextOy - targetY) > SETTLE_EPSILON || Math.abs(nextVx) > SETTLE_EPSILON || Math.abs(nextVy) > SETTLE_EPSILON) {
          awake = true;
        }
      }
      pruneRipples(now);
      return awake || ripples.length > 0;
    };

    const tick = (time: number) => {
      const dt = Math.min(0.032, lastTime ? (time - lastTime) / 1000 : 0.016);
      lastTime = time;
      const awake = step(dt, time);
      draw(time);
      if (awake && !document.hidden && !reducedMotionQuery.matches) {
        frameId = requestAnimationFrame(tick);
      } else {
        running = false;
        lastTime = 0;
      }
    };

    const wake = () => {
      if (running || document.hidden) return;
      running = true;
      frameId = requestAnimationFrame(tick);
    };

    /** Reduced motion: repaint once (glow only, no springs), then sleep. */
    let paintQueued = false;
    const paintOnce = () => {
      if (paintQueued) return;
      paintQueued = true;
      requestAnimationFrame((time) => {
        paintQueued = false;
        draw(time);
      });
    };

    /** Pages with dense reading text (open chats) mark the root calm: the grid stops reacting. */
    const isCalm = () => document.documentElement.dataset.gridCalm === "true";

    const onPointerMove = (event: PointerEvent) => {
      if (isCalm()) return;
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.inside = true;
      if (reducedMotionQuery.matches) paintOnce();
      else wake();
    };

    const onPointerDown = (event: PointerEvent) => {
      if (isCalm()) return;
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.inside = true;
      if (reducedMotionQuery.matches) return;
      if (ripples.length >= RIPPLE_MAX) ripples = ripples.slice(1);
      ripples.push({ x: event.clientX, y: event.clientY, startedAt: performance.now() });
      wake();
    };

    const onPointerLeave = () => {
      pointer.inside = false;
      pointer.x = -1e5;
      pointer.y = -1e5;
      if (reducedMotionQuery.matches) paintOnce();
      else wake(); // Let the springs pull every dot back into line.
    };

    const onVisibilityChange = () => {
      if (document.hidden) {
        cancelAnimationFrame(frameId);
        running = false;
        lastTime = 0;
      } else {
        wake();
      }
    };

    const onReducedMotionChange = () => {
      if (reducedMotionQuery.matches) paintOnce();
      else wake();
    };

    // Theme switch: html class flips light/dark — re-read the palette and repaint once.
    const themeObserver = new MutationObserver(() => {
      restColor = color ?? readPalette("--grid-dot", restColor);
      hotColor = activeColor ?? readPalette("--accent", hotColor);
      paintOnce();
    });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    // Entering calm mode: release the pointer so dots settle back into line while the grid fades.
    const calmObserver = new MutationObserver(() => {
      if (isCalm()) {
        ripples = [];
        onPointerLeave();
      }
    });
    calmObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-grid-calm"] });

    resize();
    // ResizeObserver catches viewport changes that never fire a window resize
    // (e.g. mobile URL-bar collapse); the listener stays as a DPR-change fallback.
    const resizeObserver = new ResizeObserver(() => resize());
    resizeObserver.observe(canvas);
    window.addEventListener("resize", resize);
    if (!isStatic) {
      window.addEventListener("pointermove", onPointerMove, { passive: true });
      window.addEventListener("pointerdown", onPointerDown, { passive: true });
      window.addEventListener("pointerleave", onPointerLeave, { passive: true });
      window.addEventListener("blur", onPointerLeave);
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    reducedMotionQuery.addEventListener("change", onReducedMotionChange);

    return () => {
      cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
      calmObserver.disconnect();
      themeObserver.disconnect();
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointerleave", onPointerLeave);
      window.removeEventListener("blur", onPointerLeave);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      reducedMotionQuery.removeEventListener("change", onReducedMotionChange);
      ripples = [];
      staticPath = null;
    };
  }, [enabled, isStatic, gap, dotSize, radius, push, color, activeColor, background]);

  // Switched off in the profile (slow machines): no canvas, no pointer listeners, no per-frame work.
  if (!enabled) return null;

  return (
    <div className={`dot-grid-background${className ? ` ${className}` : ""}`} aria-hidden="true">
      <canvas ref={canvasRef} className="dot-grid-background__canvas" />
      {children}
    </div>
  );
}
