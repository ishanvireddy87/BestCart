import { describe, expect, it } from "vitest";

import { href, parseHash } from "./route";
import { asTheme, displayName } from "./session";
import { userOut } from "./fixtures";

describe("routes", () => {
  it("reads a route from the address, and falls back to the compare page", () => {
    expect(parseHash("#/history")).toBe("history");
    expect(parseHash("#settings")).toBe("settings");
    expect(parseHash("")).toBe("compare");
    expect(parseHash("#/nowhere")).toBe("compare");
  });

  it("writes addresses that read back the same", () => {
    for (const route of ["compare", "history", "list", "settings", "signin", "signup"] as const) {
      expect(parseHash(href(route))).toBe(route);
    }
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
