import { describe, expect, it } from "vitest";
import { confidenceLabel, percent, titleCase, toCanvas } from "./format";

describe("format", () => {
  it("rounds rates the way the badge reads them", () => {
    expect(percent(14 / 23)).toBe("61%");
    expect(percent(null)).toBe("—");
  });

  it("names the three confidence levels", () => {
    expect(confidenceLabel("solid")).toBe("Solid sample");
    expect(confidenceLabel("limited")).toBe("Limited sample");
    expect(confidenceLabel("weak")).toBe("Thin sample");
  });

  it("title-cases feed ids without inventing a landing spot", () => {
    expect(titleCase("toxic-screen")).toBe("Toxic Screen");
    expect(titleCase("operator")).toBe("Operator");
  });

  it("flips feed y so the canvas origin stays at the top", () => {
    expect(toCanvas(0.25, 0.25, 100, 200)).toEqual({ x: 25, y: 150 });
  });
});
