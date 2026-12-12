// Gold units, mirroring services/api/app/domain/units.py: integer milligrams, purity in parts
// per thousand, fine = gross x purity / 1000 rounded half to even.

export const PURITIES = [
  { ppt: 916, label: "22K", note: "916 hallmark" },
  { ppt: 750, label: "18K", note: "750" },
  { ppt: 999, label: "24K", note: "fine gold" },
  { ppt: 585, label: "14K", note: "585" },
] as const;

export function fineMg(grossMg: number, purityPpt: number): number {
  const n = grossMg * purityPpt;
  const q = Math.floor(n / 1000);
  const r = n - q * 1000;
  if (r > 500) return q + 1;
  if (r < 500) return q;
  return q % 2 === 0 ? q : q + 1; // half to even
}

/** "19.907" -> 19907. Exact: parses digits, never goes through floating point. */
export function gramsToMg(reading: string): number {
  const m = /^(\d{1,4})\.(\d{2,3})$/.exec(reading.trim());
  if (!m) throw new Error(`not a scale reading: ${reading}`);
  return Number(m[1]) * 1000 + Number(m[2].padEnd(3, "0"));
}

export const READING_RE = /^\d{1,4}\.\d{2,3}$/;

/** 19907 -> "19.907" */
export function mgToGrams(mg: number, decimals = 3): string {
  const sign = mg < 0 ? "-" : "";
  const a = Math.abs(mg);
  const g = Math.floor(a / 1000);
  const frac = String(a % 1000).padStart(3, "0").slice(0, decimals);
  return decimals > 0 ? `${sign}${g}.${frac}` : `${sign}${g}`;
}
