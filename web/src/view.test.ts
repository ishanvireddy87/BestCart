import { describe, expect, it } from "vitest";

import {
  cheapestOf,
  errorMessage,
  extraVersusCheapest,
  humanize,
  savingVersusWorst,
  unpricedReason,
} from "./view";

const a = { platform: "A", complete: true, total_paise: 13500, missing: [] };
const b = { platform: "B", complete: true, total_paise: 13700, missing: [] };
const c = { platform: "C", complete: false, total_paise: null, missing: ["Cola"] };

describe("view helpers", () => {
  it("measures every priced platform against the cheapest, in whole paise", () => {
    const extra = extraVersusCheapest([a, b, c]);
    expect(extra.get("A")).toBe(0);
    expect(extra.get("B")).toBe(200);
    expect(extra.has("C")).toBe(false);
  });

  it("has no extra amounts when nothing is priced", () => {
    expect(extraVersusCheapest([c]).size).toBe(0);
  });

  it("reports the spread between cheapest and dearest, or null with fewer than two", () => {
    expect(savingVersusWorst([a, b, c])).toBe(200);
    expect(savingVersusWorst([a, c])).toBeNull();
  });

  it("finds the cheapest priced platform", () => {
    expect(cheapestOf([b, c, a])).toEqual(["A", 13500]);
    expect(cheapestOf([c])).toBeNull();
  });

  it("explains why a platform could not be priced", () => {
    expect(unpricedReason({ problem: "adapter failed", missing: [] })).toBe("adapter failed");
    expect(unpricedReason({ problem: null, missing: ["Cola", "Chips"] })).toBe(
      "No matching listing for: Cola, Chips",
    );
    expect(unpricedReason({ problem: null, missing: [] })).toBe("Could not be priced.");
  });

  it("makes codes readable and errors printable", () => {
    expect(humanize("delivery_fee")).toBe("Delivery fee");
    expect(errorMessage(new Error("boom"))).toBe("boom");
    expect(errorMessage("odd")).toBe("request failed");
  });
});
