// Ed25519 check of a Work Passport in the browser (build.md 5.9). Pure JS (noble), so it also works on a phone
// opening an http:// LAN link, where WebCrypto is not available. The signature covers the exact payload text.
import * as ed from "@noble/ed25519";
import { sha512 } from "@noble/hashes/sha512";

ed.etc.sha512Sync = (...m) => sha512(ed.etc.concatBytes(...m));

const fromB64u = (s: string) => {
  const b = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (s.length % 4)) % 4));
  return Uint8Array.from(b, (c) => c.charCodeAt(0));
};

export function verifyPassport(payloadText: string, signatureB64u: string, publicKeyB64u: string): boolean {
  try {
    return ed.verify(fromB64u(signatureB64u), new TextEncoder().encode(payloadText), fromB64u(publicKeyB64u));
  } catch {
    return false;
  }
}
