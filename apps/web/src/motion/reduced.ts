// Reduced motion: the phone's setting, or the in-app switch (build.md 8.1).
import { useSyncExternalStore } from "react";

const KEY = "sonasetu.reduceMotion";
const listeners = new Set<() => void>();
const mq = typeof window !== "undefined" ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

function compute(): boolean {
  const pref = typeof localStorage !== "undefined" ? localStorage.getItem(KEY) : null;
  if (pref === "on") return true;
  if (pref === "off") return false;
  return mq?.matches ?? false;
}

let current = compute();
function apply() {
  current = compute();
  document.documentElement.classList.toggle("reduce-motion", current);
  listeners.forEach((l) => l());
}
mq?.addEventListener("change", apply);
if (typeof document !== "undefined") apply();

export function reducedMotion(): boolean {
  return current;
}

export function setReducedMotion(on: boolean | null) {
  if (on === null) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, on ? "on" : "off");
  apply();
}

export function useReducedMotion(): boolean {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => current,
    () => false,
  );
}
