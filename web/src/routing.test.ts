import { describe, expect, it } from "vitest";

import { userOut } from "./fixtures";
import { href, parseHash, parseLocation } from "./route";
import { asTheme, displayName } from "./session";

describe("routes", () => {
  it("reads a route from the address, and falls back to the select page", () => {
    expect(parseHash("#/history")).toBe("history");
    expect(parseHash("#settings")).toBe("settings");
    expect(parseHash("#/compare")).toBe("compare");
    expect(parseHash("")).toBe("home");
    expect(parseHash("#/nowhere")).toBe("home");
  });

  it("writes addresses that read back the same", () => {
    const all = [
      "home",
      "aisle",
      "compare",
      "history",
      "list",
      "settings",
      "signin",
      "signup",
    ] as const;
    for (const route of all) {
      expect(parseHash(href(route))).toBe(route);
    }
  });

  it("carries the section id on the aisle route only", () => {
    expect(parseLocation("#/aisle/ice-cream")).toEqual({ route: "aisle", arg: "ice-cream" });
    expect(parseLocation("#/aisle")).toEqual({ route: "aisle", arg: null });
    expect(parseLocation("#/history/extra")).toEqual({ route: "history", arg: null });
    expect(parseLocation("#/aisle/%E0%A4%A")).toEqual({ route: "aisle", arg: null });
    expect(href("aisle", "ice cream")).toBe("#/aisle/ice%20cream");
    expect(parseLocation(href("aisle", "ice cream")).arg).toBe("ice cream");
  });
});

describe("session helpers", () => {
  it("accepts only the three themes", () => {
    expect(asTheme("dark")).toBe("dark");
    expect(asTheme("light")).toBe("light");
    expect(asTheme("system")).toBe("system");
    expect(asTheme("neon")).toBe("system");
  });

  it("shows the name, or the email when there is no name", () => {
    expect(displayName(userOut({ display_name: " Asha " }))).toBe("Asha");
    expect(displayName(userOut({ display_name: "  " }))).toBe("asha@example.com");
  });
});
