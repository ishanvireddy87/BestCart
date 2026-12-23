// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import type { AddItemRequest } from "./api/types";
import { catalogOut, fakeClient, listItem, listOut, productCompare, userOut } from "./fixtures";

beforeEach(() => {
  window.location.hash = "";
  document.documentElement.removeAttribute("data-theme");
});
afterEach(cleanup);

const shop = { catalog: async () => catalogOut(), productCompare: async () => productCompare() };
const signedIn = { me: async () => ({ enabled: true, user: userOut() }), ...shop };
const guest = { me: async () => ({ enabled: true, user: null }), ...shop };

async function openCompare() {
  fireEvent.click(await screen.findByRole("button", { name: /Compare and add Lay's Classic Salted/ }));
  return within(await screen.findByRole("dialog"));
}

describe("the aisle page", () => {
  it("lists a section's products with the lowest price and says the prices are synthetic", async () => {
    window.location.hash = "#/aisle/chips";
    render(<App client={fakeClient(signedIn)} />);
    expect(await screen.findByRole("heading", { name: "Chips" })).toBeTruthy();
    expect(screen.getByText("Lay's Classic Salted")).toBeTruthy();
    expect(screen.getByText("from \u20b918.00 on Zepto")).toBeTruthy();
    expect(screen.getByText(/Synthetic prices/)).toBeTruthy();
  });

  it("switches section from the aisle links", async () => {
    window.location.hash = "#/aisle/chips";
    render(<App client={fakeClient(signedIn)} />);
    fireEvent.click(await screen.findByRole("link", { name: "Dairy" }));
    expect(await screen.findByRole("heading", { name: "Dairy" })).toBeTruthy();
    expect(screen.getByText("Amul Taaza Milk")).toBeTruthy();
  });

  it("opens an aisle from its tile on the select page", async () => {
    render(<App client={fakeClient(signedIn)} />);
    fireEvent.click((await screen.findByText("Chips")).closest("button") as HTMLButtonElement);
    expect(await screen.findByRole("heading", { name: "Chips" })).toBeTruthy();
  });

  it("says so when the aisle does not exist or the catalog fails", async () => {
    window.location.hash = "#/aisle/nowhere";
    render(<App client={fakeClient(signedIn)} />);
    expect((await screen.findByRole("alert")).textContent).toBe("That aisle does not exist.");
    cleanup();
    window.location.hash = "#/aisle/chips";
    const failing = fakeClient({
      ...signedIn,
      catalog: async () => {
        throw new ApiError(503, "catalog not available");
      },
    });
    render(<App client={failing} />);
    expect((await screen.findByRole("alert")).textContent).toBe("catalog not available");
  });
});

describe("compare before adding", () => {
  it("shows the price on every app, the cheapest, the gap and what is unavailable", async () => {
    window.location.hash = "#/aisle/chips";
    render(<App client={fakeClient(signedIn)} />);
    const dialog = await openCompare();
    expect(await dialog.findByText("Cheapest")).toBeTruthy();
    expect(dialog.getByText("\u20b918.00")).toBeTruthy();
    expect(dialog.getByText("\u20b92.00 more")).toBeTruthy();
    expect(dialog.getByText("Not available right now")).toBeTruthy();
    expect(dialog.queryByRole("button", { name: "Add to list on Zomato" })).toBeNull();
    expect(dialog.getByText(/item prices/)).toBeTruthy();
  });

  it("adds the item on the chosen app and updates the cart icon", async () => {
    window.location.hash = "#/aisle/chips";
    const sent: AddItemRequest[] = [];
    let count = 0;
    const client = fakeClient({
      ...signedIn,
      list: async () => listOut({ count }),
      addItem: async (body) => {
        sent.push(body);
        count = body.quantity ?? 1;
        return listItem();
      },
    });
    render(<App client={client} />);
    const dialog = await openCompare();
    fireEvent.change(await dialog.findByLabelText("Quantity"), { target: { value: "3" } });
    fireEvent.click(await dialog.findByRole("button", { name: "Add to list on Swiggy" }));
    expect(await dialog.findByText("Added to your list on Swiggy.")).toBeTruthy();
    expect(sent).toEqual([{ product_id: "lays-classic-salted-52-g", platform: "Swiggy", quantity: 3 }]);
    expect(await screen.findByRole("link", { name: "Your list, 3 items" })).toBeTruthy();
  });

  it("shows the server's message when adding fails", async () => {
    window.location.hash = "#/aisle/chips";
    const client = fakeClient({
      ...signedIn,
      addItem: async () => {
        throw new ApiError(409, "Lay's Classic Salted is not available on Swiggy");
      },
    });
    render(<App client={client} />);
    const dialog = await openCompare();
    fireEvent.click(await dialog.findByRole("button", { name: "Add to list on Swiggy" }));
    expect((await dialog.findByRole("alert")).textContent).toBe(
      "Lay's Classic Salted is not available on Swiggy",
    );
  });

  it("lets a guest compare but asks them to sign in to add", async () => {
    window.location.hash = "#/aisle/chips";
    render(<App client={fakeClient(guest)} />);
    const dialog = await openCompare();
    expect(await dialog.findByText("Cheapest")).toBeTruthy();
    expect(dialog.getByText("Sign in to add this to a list.")).toBeTruthy();
    expect(dialog.queryByRole("button", { name: /Add to list on/ })).toBeNull();
  });

  it("explains that lists need accounts when the server has none", async () => {
    window.location.hash = "#/aisle/chips";
    render(<App client={fakeClient(shop)} />);
    const dialog = await openCompare();
    expect(await dialog.findByText(/Lists need accounts/)).toBeTruthy();
  });

  it("shows an error when the comparison cannot load, and closes with Escape", async () => {
    window.location.hash = "#/aisle/chips";
    const client = fakeClient({
      ...signedIn,
      productCompare: async () => {
        throw new ApiError(404, "no such product");
      },
    });
    render(<App client={client} />);
    const dialog = await openCompare();
    expect((await dialog.findByRole("alert")).textContent).toBe("no such product");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
