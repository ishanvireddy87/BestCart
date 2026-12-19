import { describe, expect, it } from "vitest";

import { ApiError, createClient, type Fetch } from "./client";

interface Call {
  url: string;
  init?: RequestInit;
}

function fake(status: number, body: unknown, raw?: string) {
  const calls: Call[] = [];
  const fn: Fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response(raw ?? JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
  return { fn, calls };
}

describe("api client", () => {
  it("lists platforms with a plain GET", async () => {
    const { fn, calls } = fake(200, [{ platform: "A", synthetic: true }]);
    const result = await createClient(fn).platforms();
    expect(calls[0].url).toBe("/platforms");
    expect(result).toEqual([{ platform: "A", synthetic: true }]);
  });

  it("posts a comparison as JSON", async () => {
    const { fn, calls } = fake(200, { status: "done" });
    await createClient(fn).compare({ request_text: "ice cream" });
    expect(calls[0].url).toBe("/compare");
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ request_text: "ice cream" });
  });

  it("posts an answer to the right thread, URL-encoded", async () => {
    const { fn, calls } = fake(200, { status: "done" });
    await createClient(fn).answer("t 1", { answer: "skip" });
    expect(calls[0].url).toBe("/compare/t%201/answer");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ answer: "skip" });
  });

  it("reads history with a limit and one item by id", async () => {
    const { fn, calls } = fake(200, []);
    const client = createClient(fn);
    await client.history();
    await client.history(5);
    await client.historyItem(7);
    expect(calls.map((call) => call.url)).toEqual([
      "/history?limit=20",
      "/history?limit=5",
      "/history/7",
    ]);
  });

  it("turns a FastAPI detail message into an ApiError", async () => {
    const { fn } = fake(503, { detail: "history is not set up" });
    const failure = createClient(fn).history();
    await expect(failure).rejects.toBeInstanceOf(ApiError);
    await expect(failure).rejects.toMatchObject({ status: 503, message: "history is not set up" });
  });

  it("falls back to a generic message for validation errors and non-JSON bodies", async () => {
    const validation = fake(422, { detail: [{ msg: "field required" }] });
    await expect(createClient(validation.fn).compare({ request_text: "" })).rejects.toMatchObject({
      status: 422,
      message: "request failed (422)",
    });
    const broken = fake(500, null, "<html>oops</html>");
    await expect(createClient(broken.fn).platforms()).rejects.toMatchObject({
      message: "request failed (500)",
    });
  });
});
