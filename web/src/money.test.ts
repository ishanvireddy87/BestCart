import { describe, expect, it } from "vitest";

import { formatPaise } from "./money";

describe("formatPaise", () => {
  it("formats whole paise as rupees with two decimals", () => {
    expect(formatPaise(0)).toBe("₹0.00");
    expect(formatPaise(5)).toBe("₹0.05");
    expect(formatPaise(1999)).toBe("₹19.99");
    expect(formatPaise(100)).toBe("₹1.00");
  });

  it("uses Indian digit grouping", () => {
    expect(formatPaise(123456)).toBe("₹1,234.56");
    expect(formatPaise(12345678)).toBe("₹1,23,456.78");
    expect(formatPaise(123456789)).toBe("₹12,34,567.89");
  });

  it("puts the sign in front of the rupee symbol", () => {
    expect(formatPaise(-150)).toBe("-₹1.50");
  });

  it("refuses anything that is not a whole number of paise", () => {
    expect(() => formatPaise(0.5)).toThrow(RangeError);
    expect(() => formatPaise(Number.NaN)).toThrow(RangeError);
    expect(() => formatPaise(2 ** 53)).toThrow(RangeError);
  });
});
