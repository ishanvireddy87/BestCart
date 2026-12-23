// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { App } from "./App";
import { ApiError, type Client } from "./api/client";
import type { ChangeItemRequest, ListItemOut } from "./api/types";
import { fakeClient, listItem, listOut, productCompare, userOut } from "./fixtures";
import { checkoutOut } from "./fixtures-checkout";

beforeEach(() => {
  window.location.hash = "#/list";
  document.documentElement.removeAttribute("data-theme");
});
afterEach(cleanup);

const asha = { me: async () => ({ enabled: true, user: userOut() }) };
const NAME = "Lay's Classic Salted";

interface State {
  items: ListItemOut[];
}

function listClient(state: State, extra: Partial<Client> = {}) {
  const sum = (field: "quantity" | "line_total_paise") =>
    state.items.reduce((total, item) => total + item[field], 0);
  return fakeClient({
    ...asha,
    list: async () =>
      listOut({
        items: state.items,
        count: sum("quantity"),
        saved_total_paise: sum("line_total_paise"),
      }),
    ...extra,
  });
}

const milk = () =>
  listItem({
    id: 2,
    product_id: "p2",
    name: "Amul Taaza Milk",
    size_label: "500 ml",
    platform: "Swiggy",
    price_paise: 3000,
    quantity: 1,
    line_total_paise: 3000,
  });

describe("changing the list", () => {
  it("changes a quantity, then refreshes the list and the cart icon", async () => {
    const state: State = { items: [listItem()] };
    const sent: Array<[number, ChangeItemRequest]> = [];
    const client = listClient(state, {
      changeItem: async (id, body) => {
        sent.push([id, body]);
        const quantity = body.quantity ?? 2;
        state.items = [listItem({ quantity, line_total_paise: 2000 * quantity })];
        return state.items[0];
      },
    });
    render(<App client={client} />);
    expect(await screen.findByRole("link", { name: "Your list, 2 items" })).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: `Increase quantity of ${NAME}` }));
    await waitFor(() => expect(sent).toEqual([[1, { quantity: 3 }]]));
    expect(await screen.findByText("3 \u00d7 \u20b920.00")).toBeTruthy();
    expect(await screen.findByRole("link", { name: "Your list, 3 items" })).toBeTruthy();
  });

  it("does not let the quantity go below one", async () => {
    const state: State = { items: [listItem({ quantity: 1, line_total_paise: 2000 })] };
    render(<App client={listClient(state)} />);
    const button = (await screen.findByRole("button", {
      name: `Decrease quantity of ${NAME}`,
    })) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("removes an item and invites the person to add more", async () => {
    const state: State = { items: [listItem()] };
    const removed: number[] = [];
    const client = listClient(state, {
      removeItem: async (id) => {
        removed.push(id);
        state.items = [];
        return { status: "removed" };
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: `Remove ${NAME}` }));
    expect(await screen.findByText(/Nothing here yet/)).toBeTruthy();
    expect(removed).toEqual([1]);
    expect(screen.queryByRole("button", { name: "Check my list" })).toBeNull();
  });

  it("moves an item to another app that has it today", async () => {
    const state: State = { items: [listItem()] };
    const sent: Array<[number, ChangeItemRequest]> = [];
    const client = listClient(state, {
      productCompare: async () => productCompare(),
      changeItem: async (id, body) => {
        sent.push([id, body]);
        state.items = [listItem({ platform: body.platform ?? "Zepto" })];
        return state.items[0];
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: `Change app for ${NAME}` }));
    expect(screen.queryByRole("button", { name: `Move ${NAME} to Zomato` })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: `Move ${NAME} to Swiggy` }));
    await waitFor(() => expect(sent).toEqual([[1, { platform: "Swiggy" }]]));
    expect(await screen.findByText("on Swiggy")).toBeTruthy();
  });

  it("shows the server's message when a change fails", async () => {
    const state: State = { items: [milk()] };
    const client = listClient(state, {
      changeItem: async () => {
        throw new ApiError(409, "Amul Taaza Milk is not available on Zepto");
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Increase quantity of Amul Taaza Milk" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "Amul Taaza Milk is not available on Zepto",
    );
  });

  it("points out when the items are spread across apps", async () => {
    const state: State = { items: [listItem(), milk()] };
    render(<App client={listClient(state)} />);
    expect(await screen.findByText(/spread across 2 apps/)).toBeTruthy();
  });
});

describe("checking the list", () => {
  it("warns to add items from the same platform and prices every app", async () => {
    const state: State = { items: [listItem(), milk()] };
    const client = listClient(state, { checkout: async () => checkoutOut() });
    const { container } = render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Check my list" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Add items from the same platform");
    expect(alert.textContent).toContain("Your list is spread across Swiggy and Zepto.");
    expect(screen.getByText("Best single app")).toBeTruthy();
    expect(screen.getByText("Zepto, \u20b9113.00")).toBeTruthy();
    const names = Array.from(container.querySelectorAll(".cards .name")).map((n) => n.textContent);
    expect(names).toEqual(["Zepto", "Swiggy", "Zomato"]);
    expect(screen.getByText("No matching listing for: Cola 750 ml")).toBeTruthy();
    expect(
      screen.getByText(/Estimated with your HDFC card, Swiggy membership, first-order offers on/),
    ).toBeTruthy();
  });

  it("shows no warning when everything is on one app", async () => {
    const state: State = { items: [listItem()] };
    const message = "All items are on Zepto. Estimated total: \u20b9113.00.";
    const client = listClient(state, {
      checkout: async () =>
        checkoutOut({ alert: null, same_platform: true, message, list_platforms: ["Zepto"] }),
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Check my list" }));
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.queryByText("Add items from the same platform")).toBeNull();
    expect(screen.queryByText("Best single app")).toBeNull();
  });

  it("checks again after the list changes", async () => {
    const state: State = { items: [listItem(), milk()] };
    let checks = 0;
    const client = listClient(state, {
      checkout: async () => {
        checks += 1;
        return checkoutOut();
      },
      changeItem: async (id, body) => {
        state.items = state.items.map((item) =>
          item.id === id ? { ...item, quantity: body.quantity ?? item.quantity } : item,
        );
        return state.items[0];
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Check my list" }));
    await screen.findByText("Best single app");
    fireEvent.click(await screen.findByRole("button", { name: `Increase quantity of ${NAME}` }));
    await waitFor(() => expect(checks).toBe(2));
  });

  it("shows the server's message when the check fails", async () => {
    const state: State = { items: [listItem()] };
    const client = listClient(state, {
      checkout: async () => {
        throw new ApiError(503, "your list is not set up; run: alembic upgrade head");
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Check my list" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "your list is not set up; run: alembic upgrade head",
    );
  });
});
