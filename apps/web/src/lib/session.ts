// Demo sign-in (build.md section 8: "role picker for demo (phone + OTP mocked)").
import { useSyncExternalStore } from "react";

export interface Session { role: "jeweller"; shopId: string; shopName: string; phone: string }

const KEY = "sonasetu.session";
const listeners = new Set<() => void>();
let cached: Session | null = read();

function read(): Session | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "null");
  } catch {
    return null;
  }
}

export function signIn(s: Session) {
  localStorage.setItem(KEY, JSON.stringify(s));
  cached = s;
  listeners.forEach((l) => l());
}

export function signOut() {
  localStorage.removeItem(KEY);
  cached = null;
  listeners.forEach((l) => l());
}

export function useSession(): Session | null {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => cached);
}
