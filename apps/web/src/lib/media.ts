// Layout switch: phone (< 1024 px) vs laptop (build.md 8.1 "Two layouts, one app").
import { useSyncExternalStore } from "react";

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (l) => { const m = window.matchMedia(query); m.addEventListener("change", l); return () => m.removeEventListener("change", l); },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

export const useDesktop = () => useMedia("(min-width: 1024px)");
