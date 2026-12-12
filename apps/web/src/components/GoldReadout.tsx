// Every gold weight that changes on screen rolls like a scale display settling (React Bits Counter,
// build.md 8.1). The exact value is always in aria-label and in data-value for tests.
import Counter from "./bits/Counter";

export function GoldReadout({ mg, size = 56, unit = "g", className = "", color = "inherit", weight = 600 }:
  { mg: number; size?: number | string; unit?: string; className?: string; color?: string; weight?: number }) {
  const g = mg / 1000;
  return (
    <span className={`inline-flex items-baseline gap-2 font-display ${className}`} aria-label={`${g.toFixed(3)} grams`} data-value={g.toFixed(3)}>
      <Counter value={g} decimals={3} locale="en-IN" fontSize={size} fontWeight={weight} textColor={color}
        duration={0.9} stagger={0.05} bounce={0.15} />
      {unit && <span className="font-sans font-medium opacity-70" style={{ fontSize: typeof size === "number" ? Math.max(14, size * 0.36) : "0.4em" }}>{unit}</span>}
    </span>
  );
}
