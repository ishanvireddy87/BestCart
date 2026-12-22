import { describe, expect, it } from "vitest";

import { createClient, type Fetch } from "./client";

function recorder(body: unknown = {}) {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  const fn: Fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };
  return { fn, calls };
}

describe("account and list calls", () => {
  it("reads who is signed in and the list with plain GETs", async () => {
    const { fn, calls } = recorder();
    const client = createClient(fn);
    await client.me();
    await client.list();
    expect(calls.map((call) => call.url)).toEqual(["/auth/me", "/list"]);
    expect(calls.every((call) => call.init === undefined)).toBe(true);
  });

  it("signs up, signs in, signs out and deletes an account with POST", async () => {
    const { fn, calls } = recorder();
    const client = createClient(fn);
    await client.signup({ email: "a@example.com", password: "long enough pw", display_name: "A" });
    await client.login({ email: "a@example.com", password: "long enough pw" });
    await client.logout();
    await client.deleteAccount({ password: "long enough pw" });
    expect(calls.map((call) => [call.url, call.init?.method])).toEqual([
      ["/auth/signup", "POST"],
      ["/auth/login", "POST"],
      ["/auth/logout", "POST"],
      ["/auth/delete-account", "POST"],
    ]);
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      email: "a@example.com",
      password: "long enough pw",
      display_name: "A",
    });
    expect(calls[2].init?.body).toBeUndefined();
  });

  it("saves settings with PUT", async () => {
    const { fn, calls } = recorder();
    await createClient(fn).saveSettings({
      display_name: "A",
      theme: "dark",
      bank: null,
      memberships: ["swiggy"],
      first_order: true,
    });
    expect(calls[0].url).toBe("/auth/settings");
    expect(calls[0].init?.method).toBe("PUT");
    expect(JSON.parse(String(calls[0].init?.body)).memberships).toEqual(["swiggy"]);
  });
});
