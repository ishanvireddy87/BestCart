// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import type { ComparisonRecord } from "./api/types";
import { Ranking } from "./components/Ranking";
import { comparison, fakeClient, platformOut } from "./fixtures";

beforeEach(() => {
  window.location.hash = "#/compare";
});
afterEach(cleanup);

const ranking = [
  platformOut({
    platform: "Alpha",
    total_paise: 13500,
    items_subtotal_paise: 14000,
    fees: [
      {
        kind: "delivery_fee",
        listed_paise: 3000,
        charged_paise: 0,
        waived_reason: "Free delivery above Rs 199",
      },
      { kind: "platform_fee", listed_paise: 500, charged_paise: 500 },
    ],
    discounts: [{ kind: "coupon", code: "SAVE10", amount_paise: 1000 }],
  }),
  platformOut({ platform: "Beta", total_paise: 13700 }),
  platformOut({
    platform: "Gamma",
    complete: false,
    total_paise: null,
    missing: ["Coca-Cola 750 ml"],
  }),
];

const done = comparison({
  ranking,
  data: { live: [], synthetic: ["Alpha", "Beta", "Gamma"] },
  warnings: ["Gamma was left out"],
  explanation: "Alpha is cheapest.",
  explanation_source: "template",
});

function typeRequest(text: string) {
  fireEvent.change(screen.getByLabelText("Your request"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Compare prices" }));
}

describe("Ranking", () => {
  it("shows integer paise as rupees, in the order given, with the gap to the cheapest", () => {
    const { container } = render(<Ranking response={done} />);
    const totals = Array.from(container.querySelectorAll(".total")).map((node) => node.textContent);
    expect(totals).toEqual(["\u20b9135.00", "\u20b9137.00"]);
    expect(screen.getByText("Cheapest")).toBeTruthy();
    expect(screen.getByText("\u20b92.00 more than the cheapest")).toBeTruthy();
  });

  it("labels synthetic platforms and says the prices are not real", () => {
    const { container } = render(<Ranking response={done} />);
    expect(container.querySelectorAll(".badge-synthetic").length).toBe(3);
    expect(container.querySelector(".banner-synthetic")?.textContent).toContain("not real prices");
  });

  it("labels live platforms separately", () => {
    const response = comparison({
      ranking: [platformOut({ platform: "Instamart", synthetic: false })],
      data: { live: ["Instamart"], synthetic: [] },
    });
    const { container } = render(<Ranking response={response} />);
    expect(container.querySelectorAll(".badge-live").length).toBe(1);
    expect(container.querySelector(".banner-synthetic")).toBeNull();
  });

  it("shows an unpriced platform with its reason and no total", () => {
    const { container } = render(<Ranking response={done} />);
    expect(screen.getByText("No matching listing for: Coca-Cola 750 ml")).toBeTruthy();
    expect(container.querySelectorAll(".total").length).toBe(2);
    expect(screen.getByText("Not priced")).toBeTruthy();
  });

  it("shows the fee, waiver, discount, warning and explanation details", () => {
    render(<Ranking response={done} />);
    expect(screen.getByText("Free delivery above Rs 199")).toBeTruthy();
    expect(screen.getByText("\u2212\u20b910.00")).toBeTruthy();
    expect(screen.getByText("Gamma was left out")).toBeTruthy();
    expect(screen.getByText("Alpha is cheapest.")).toBeTruthy();
  });
});

describe("CompareScreen", () => {
  it("sends the request and shows the ranking", async () => {
    const sent: string[] = [];
    const client = fakeClient({
      compare: async (body) => {
        sent.push(body.request_text);
        return done;
      },
    });
    render(<App client={client} />);
    typeRequest("  Amul Vanilla Ice Cream 500 ml ");
    expect(await screen.findByText("Alpha is cheapest.")).toBeTruthy();
    expect(sent).toEqual(["Amul Vanilla Ice Cream 500 ml"]);
  });

  it("does not call the API for an empty request", () => {
    const client = fakeClient();
    render(<App client={client} />);
    fireEvent.click(screen.getByRole("button", { name: "Compare prices" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("fills the box from an example", () => {
    render(<App client={fakeClient()} />);
    fireEvent.click(screen.getByRole("button", { name: "Amul Vanilla Ice Cream 500 ml" }));
    expect((screen.getByLabelText("Your request") as HTMLTextAreaElement).value).toBe(
      "Amul Vanilla Ice Cream 500 ml",
    );
  });

  it("asks the clarification question and sends the chosen option to the same thread", async () => {
    const answers: Array<[string, string]> = [];
    const client = fakeClient({
      compare: async () =>
        comparison({
          status: "needs_clarification",
          thread_id: "t1",
          question: "Which Amul product?",
          options: ["Amul Vanilla 500 ml", "Amul Vanilla 1 Ltr"],
        }),
      answer: async (threadId, body) => {
        answers.push([threadId, body.answer]);
        return done;
      },
    });
    render(<App client={client} />);
    typeRequest("Amul");
    expect(await screen.findByText("Which Amul product?")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Amul Vanilla 1 Ltr" }));
    expect(await screen.findByText("Alpha is cheapest.")).toBeTruthy();
    expect(answers).toEqual([["t1", "Amul Vanilla 1 Ltr"]]);
  });

  it("sends skip when the person skips the question", async () => {
    const answers: string[] = [];
    const client = fakeClient({
      compare: async () =>
        comparison({
          status: "needs_clarification",
          thread_id: "t2",
          question: "Which one?",
          options: ["X"],
        }),
      answer: async (_threadId, body) => {
        answers.push(body.answer);
        return done;
      },
    });
    render(<App client={client} />);
    typeRequest("thing");
    fireEvent.click(await screen.findByRole("button", { name: "Skip" }));
    expect(await screen.findByText("Alpha is cheapest.")).toBeTruthy();
    expect(answers).toEqual(["skip"]);
  });

  it("shows the API's message when a request fails", async () => {
    const client = fakeClient({
      compare: async () => {
        throw new ApiError(503, "the model is not configured");
      },
    });
    render(<App client={client} />);
    typeRequest("anything");
    expect((await screen.findByRole("alert")).textContent).toBe("the model is not configured");
  });

  it("shows an error status from the agent", async () => {
    const client = fakeClient({
      compare: async () => comparison({ status: "error", error: "the step limit was reached" }),
    });
    render(<App client={client} />);
    typeRequest("anything");
    expect((await screen.findByRole("alert")).textContent).toBe("the step limit was reached");
  });
});

describe("HistoryScreen", () => {
  const record: ComparisonRecord = {
    id: 1,
    as_of: "2026-12-19",
    request_text: "two Lay's Classic",
    explanation: "Alpha wins on total.",
    warnings: [],
    platforms: [
      { platform: "Alpha", synthetic: true, complete: true, total_paise: 13500, missing: [] },
      {
        platform: "Beta",
        synthetic: true,
        complete: false,
        total_paise: null,
        problem: "adapter failed",
        missing: [],
      },
    ],
  };

  it("lists past comparisons with the cheapest platform and opens one", async () => {
    render(<App client={fakeClient({ history: async () => [record] })} />);
    fireEvent.click(screen.getByRole("link", { name: "History" }));
    expect(await screen.findByText("two Lay's Classic")).toBeTruthy();
    expect(screen.getByText(/Cheapest: Alpha \u20b9135\.00/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(screen.getByText("Alpha wins on total.")).toBeTruthy();
    expect(screen.getByText("adapter failed")).toBeTruthy();
  });

  it("says so when there is no history yet", async () => {
    render(<App client={fakeClient({ history: async () => [] })} />);
    fireEvent.click(screen.getByRole("link", { name: "History" }));
    expect(await screen.findByText("No comparisons yet.")).toBeTruthy();
  });

  it("shows an error when history cannot be loaded", async () => {
    const client = fakeClient({
      history: async () => {
        throw new ApiError(503, "history is not set up");
      },
    });
    render(<App client={client} />);
    fireEvent.click(screen.getByRole("link", { name: "History" }));
    expect((await screen.findByRole("alert")).textContent).toBe("history is not set up");
  });
});
