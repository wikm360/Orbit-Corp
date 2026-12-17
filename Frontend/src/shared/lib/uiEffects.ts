"use client";

import { useSyncExternalStore } from "react";

/**
 * Optional visual effects the user can switch off on slower machines. The choice is remembered per browser
 * (localStorage) and mirrored on <html> as `data-fx-<name>="off"` so CSS can react before React hydrates
 * (the root layout sets the same attributes from an inline script).
 */
export type EffectName = "cursor" | "grid" | "glow";
export type Effects = Record<EffectName, boolean>;

export const EFFECT_NAMES: EffectName[] = ["cursor", "grid", "glow"];
const STORAGE_KEY = "orbit-fx";
/** دیفالت کاربرِ اول‌باز: نقطه‌چین و درخشش روشن، نشانگر سفارشی خاموش (تا وقتی خودش چیزی ست نکرده). */
const DEFAULTS: Effects = { cursor: false, grid: true, glow: true };

let state: Effects = DEFAULTS;
let loaded = false;
const listeners = new Set<() => void>();

function read(): Effects {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "{}") as Partial<Effects>;
    // نقطه‌چین/درخشش فقط با «صریحاً خاموش» می‌میرند؛ نشانگر فقط با «صریحاً روشن» زنده می‌شود (دیفالتش خاموش است).
    return { cursor: parsed.cursor === true, grid: parsed.grid !== false, glow: parsed.glow !== false };
  } catch {
    return DEFAULTS;
  }
}

function mirror(next: Effects) {
  const root = document.documentElement;
  EFFECT_NAMES.forEach((name) => {
    if (next[name]) root.removeAttribute(`data-fx-${name}`);
    else root.setAttribute(`data-fx-${name}`, "off");
  });
}

function ensureLoaded() {
  if (loaded || typeof window === "undefined") return;
  loaded = true;
  state = read();
  mirror(state);
  window.addEventListener("storage", (event) => {
    if (event.key !== STORAGE_KEY) return;
    state = read();
    mirror(state);
    listeners.forEach((listener) => listener());
  });
}

function subscribe(listener: () => void) {
  ensureLoaded();
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot(): Effects {
  ensureLoaded();
  return state;
}

export function setEffects(patch: Partial<Effects>) {
  ensureLoaded();
  state = { ...state, ...patch };
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    /* storage can be blocked; the choice then lasts for this visit only */
  }
  mirror(state);
  listeners.forEach((listener) => listener());
}

/** Current on/off state of each effect (all on during SSR / hydration). */
export function useEffects(): Effects {
  return useSyncExternalStore(subscribe, getSnapshot, () => DEFAULTS);
}
