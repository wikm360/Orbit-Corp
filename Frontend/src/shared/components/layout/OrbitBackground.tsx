"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/shared/lib/utils";

type Point = { x: number; y: number };

function paintWater(canvas: HTMLCanvasElement, time: number, pointer: Point, reduced: boolean) {
  const context = canvas.getContext("2d", { alpha: false });
  if (!context) return;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;

  const ratio = Math.min(window.devicePixelRatio || 1, 1.25);
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.fillStyle = "#0a1030";
  context.fillRect(0, 0, width, height);

  const drift = reduced ? 0 : time * 0.00012;
  const focusX = width * (0.53 + pointer.x * 0.035);
  const focusY = height * (0.04 + pointer.y * 0.025);
  const waterGlow = context.createRadialGradient(focusX, focusY, 0, focusX, height * 0.58, height * 0.9);
  waterGlow.addColorStop(0, "rgba(51, 125, 213, 0.20)");
  waterGlow.addColorStop(0.52, "rgba(20, 67, 133, 0.11)");
  waterGlow.addColorStop(1, "rgba(5, 14, 43, 0)");
  context.fillStyle = waterGlow;
  context.fillRect(0, 0, width, height);

  // Broad, soft light shafts moving slowly through the water.
  context.save();
  context.globalCompositeOperation = "screen";
  context.filter = "blur(30px)";
  for (let index = 0; index < 7; index += 1) {
    const seed = index * 1.73;
    const startX = width * (index / 6) + Math.sin(drift + seed) * width * 0.045 + pointer.x * width * 0.018;
    const endX = startX + Math.sin(drift * 0.76 + seed + 1.4) * width * 0.11;
    const beamWidth = width * (0.014 + (index % 3) * 0.006);
    const beam = context.createLinearGradient(startX, 0, endX, height * 0.82);
    beam.addColorStop(0, "rgba(130, 211, 255, 0.085)");
    beam.addColorStop(0.35, "rgba(76, 158, 255, 0.042)");
    beam.addColorStop(1, "rgba(43, 184, 180, 0)");
    context.fillStyle = beam;
    context.beginPath();
    context.moveTo(startX - beamWidth, 0);
    context.lineTo(startX + beamWidth, 0);
    context.lineTo(endX + beamWidth * 1.8, height * 0.86);
    context.lineTo(endX - beamWidth * 1.8, height * 0.86);
    context.closePath();
    context.fill();
  }
  context.filter = "none";

  // Caustic ribbons: a quiet, shifting lattice inspired by light on a pool floor.
  const rows = Math.max(12, Math.min(24, Math.round(height / 48)));
  const segments = Math.max(24, Math.min(46, Math.round(width / 42)));
  for (let row = 0; row < rows; row += 1) {
    const baseY = height * (0.42 + (row / rows) * 0.66);
    context.beginPath();
    for (let segment = 0; segment <= segments; segment += 1) {
      const x = (segment / segments) * width;
      const waveA = Math.sin(x * 0.009 + row * 0.73 + drift * (0.6 + (row % 3) * 0.1));
      const waveB = Math.sin(x * 0.018 - row * 0.4 - drift * 0.8);
      const y = baseY + waveA * 10 + waveB * 3 + Math.sin(drift + row) * 3 + pointer.y * 6;
      if (segment === 0) context.moveTo(x, y);
      else context.lineTo(x, y);
    }
    const alpha = 0.028 + ((row * 7) % 4) * 0.006;
    context.strokeStyle = `rgba(${row % 2 ? "80, 179, 255" : "75, 211, 211"}, ${alpha})`;
    context.lineWidth = row % 4 === 0 ? 1.1 : 0.65;
    context.stroke();
  }
  context.restore();
}

export function OrbitBackground({ className }: { className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;
    let lastPaint = 0;
    let pointer = { x: 0, y: 0 };

    const paint = (time: number) => {
      if (document.visibilityState !== "visible") return;
      if (motionPreference.matches) {
        paintWater(canvas, 0, { x: 0, y: 0 }, true);
        return;
      }
      if (time - lastPaint > 38) {
        paintWater(canvas, time, pointer, false);
        lastPaint = time;
      }
      frame = window.requestAnimationFrame(paint);
    };
    const onPointerMove = (event: PointerEvent) => {
      pointer = { x: event.clientX / window.innerWidth - 0.5, y: event.clientY / window.innerHeight - 0.5 };
    };
    const onPreferenceChange = () => {
      window.cancelAnimationFrame(frame);
      lastPaint = 0;
      if (document.visibilityState === "visible") frame = window.requestAnimationFrame(paint);
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("resize", onPreferenceChange, { passive: true });
    document.addEventListener("visibilitychange", onPreferenceChange);
    motionPreference.addEventListener("change", onPreferenceChange);
    frame = window.requestAnimationFrame(paint);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("resize", onPreferenceChange);
      document.removeEventListener("visibilitychange", onPreferenceChange);
      motionPreference.removeEventListener("change", onPreferenceChange);
    };
  }, []);

  return <div aria-hidden="true" className={cn("orbit-background", className)}><canvas ref={canvasRef} className="orbit-background__canvas" /></div>;
}
