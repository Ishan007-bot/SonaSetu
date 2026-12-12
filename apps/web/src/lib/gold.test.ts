import { describe, expect, it } from "vitest";
import { fineMg, gramsToMg, mgToGrams } from "./gold";

describe("gold units (same rules as the API)", () => {
  it("computes the hero order's fine gold", () => {
    expect(fineMg(19907, 916)).toBe(18235);
    expect(fineMg(17794, 916)).toBe(16299);
    expect(fineMg(820, 916)).toBe(751);
  });
  it("rounds exact halves to even", () => {
    expect(fineMg(1, 500)).toBe(0); // 0.5 -> 0
    expect(fineMg(3, 500)).toBe(2); // 1.5 -> 2
    expect(fineMg(5, 500)).toBe(2); // 2.5 -> 2
  });
  it("parses readings exactly", () => {
    expect(gramsToMg("19.907")).toBe(19907);
    expect(gramsToMg("0.62")).toBe(620);
    expect(gramsToMg("125.40")).toBe(125400);
    expect(() => gramsToMg("19.9")).toThrow();
  });
  it("formats milligrams", () => {
    expect(mgToGrams(18235)).toBe("18.235");
    expect(mgToGrams(620)).toBe("0.620");
    expect(mgToGrams(18235, 2)).toBe("18.23");
  });
});
