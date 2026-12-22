// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import type { SettingsRequest, UserOut } from "./api/types";
import { Slip } from "./components/Slip";
import { fakeClient, listItem, listOut, userOut } from "./fixtures";
import { SECTIONS } from "./sections";

beforeEach(() => {
  window.location.hash = "";
  document.documentElement.removeAttribute("data-theme");
});
afterEach(cleanup);

const guestWithAccounts = { me: async () => ({ enabled: true, user: null }) };
const signedInAsAsha = { me: async () => ({ enabled: true, user: userOut() }) };

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("the first page", () => {
  it("asks visitors to sign in first when accounts are on", async () => {
    render(<App client={fakeClient(guestWithAccounts)} />);
    expect(await screen.findByText("Welcome back")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Continue as guest" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "History" })).toBeNull();
  });

  it("lets a visitor continue as a guest to the select page", async () => {
    render(<App client={fakeClient(guestWithAccounts)} />);
    fireEvent.click(await screen.findByRole("button", { name: "Continue as guest" }));
    expect(await screen.findByText("What are you shopping for?")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Create account" })).toBeTruthy();
  });

  it("goes straight to the select page when accounts are off", async () => {
    render(<App client={fakeClient()} />);
    expect(await screen.findByText("What are you shopping for?")).toBeTruthy();
    expect(screen.queryByText("Welcome back")).toBeNull();
  });
});

describe("the select page", () => {
  it("greets the person and shows every grocery section", async () => {
    render(<App client={fakeClient(signedInAsAsha)} />);
    expect(await screen.findByText("Hi Asha")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Compare a request/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Shop by aisle/ })).toBeTruthy();
    expect(SECTIONS.map((section) => section.id)).toEqual([
      "chips",
      "chocolates",
      "drinks",
      "dairy",
      "ice-cream",
      "breakfast",
      "staples",
      "biscuits",
    ]);
    for (const section of SECTIONS) expect(screen.getByText(section.name)).toBeTruthy();
  });

  it("opens the compare page from the first choice", async () => {
    render(<App client={fakeClient(signedInAsAsha)} />);
    fireEvent.click(await screen.findByRole("button", { name: /Compare a request/ }));
    const heading = await screen.findByText("Which app is really cheapest?");
    await waitFor(() => expect(heading.closest("[hidden]")).toBeNull());
  });

  it("shows aisles as not open yet", async () => {
    render(<App client={fakeClient(signedInAsAsha)} />);
    await screen.findByText("Hi Asha");
    expect((screen.getByText("Chips").closest("button") as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("pages that need an account", () => {
  it("asks a guest to sign in before history or a list", async () => {
    window.location.hash = "#/history";
    render(<App client={fakeClient(guestWithAccounts)} />);
    expect(await screen.findByText("Sign in to keep a history")).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: "Your list" }));
    expect(await screen.findByText("Sign in to save a list")).toBeTruthy();
  });

  it("asks a guest to sign in before settings", async () => {
    window.location.hash = "#/settings";
    render(<App client={fakeClient(guestWithAccounts)} />);
    expect(await screen.findByText("Sign in to change settings")).toBeTruthy();
  });

  it("says so when the server has accounts turned off", async () => {
    window.location.hash = "#/list";
    render(<App client={fakeClient()} />);
    expect(await screen.findByText("Lists need accounts")).toBeTruthy();
  });
});

describe("signing in and out", () => {
  it("signs in and lands on the select page", async () => {
    const sent: unknown[] = [];
    const client = fakeClient({
      ...guestWithAccounts,
      login: async (body) => {
        sent.push(body);
        return userOut();
      },
    });
    render(<App client={client} />);
    await screen.findByText("Welcome back");
    fill("Email", " asha@example.com ");
    fill("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("What are you shopping for?")).toBeTruthy();
    expect(screen.getByText("Asha")).toBeTruthy();
    expect(sent).toEqual([{ email: "asha@example.com", password: "correct horse battery" }]);
  });

  it("creates an account with a name, email and password", async () => {
    const sent: unknown[] = [];
    const client = fakeClient({
      ...guestWithAccounts,
      signup: async (body) => {
        sent.push(body);
        return userOut();
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Create an account" }));
    fill("Your name", "Asha");
    fill("Email", "asha@example.com");
    fill("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("What are you shopping for?")).toBeTruthy();
    expect(sent).toEqual([
      { email: "asha@example.com", password: "correct horse battery", display_name: "Asha" },
    ]);
  });

  it("switches between the two forms", async () => {
    render(<App client={fakeClient(guestWithAccounts)} />);
    fireEvent.click(await screen.findByRole("button", { name: "Create an account" }));
    expect(await screen.findByText("Create your account")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sign in instead" }));
    expect(await screen.findByText("Welcome back")).toBeTruthy();
  });

  it("shows the server's message when sign-in fails, and lets the person retry", async () => {
    const client = fakeClient({
      ...guestWithAccounts,
      login: async () => {
        throw new ApiError(401, "wrong email or password");
      },
    });
    render(<App client={client} />);
    await screen.findByText("Welcome back");
    fill("Email", "asha@example.com");
    fill("Password", "nope nope nope");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect((await screen.findByRole("alert")).textContent).toBe("wrong email or password");
    expect((screen.getByRole("button", { name: "Sign in" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });

  it("signs out and goes back to the sign-in page", async () => {
    let called = 0;
    const client = fakeClient({
      ...signedInAsAsha,
      logout: async () => {
        called += 1;
        return { status: "ok" };
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("button", { name: "Sign out", hidden: true }));
    expect(await screen.findByText("Welcome back")).toBeTruthy();
    expect(called).toBe(1);
  });

  it("applies the saved theme", async () => {
    const client = fakeClient({
      me: async () => ({ enabled: true, user: userOut({ theme: "dark" }) }),
    });
    render(<App client={client} />);
    await waitFor(() => expect(document.documentElement.getAttribute("data-theme")).toBe("dark"));
  });
});

describe("the cart icon", () => {
  it("shows how many units are on the list", async () => {
    const client = fakeClient({
      ...signedInAsAsha,
      list: async () => listOut({ count: 3, items: [listItem()] }),
    });
    render(<App client={client} />);
    expect(await screen.findByRole("link", { name: "Your list, 3 items" })).toBeTruthy();
  });

  it("says item, not items, for one", async () => {
    const client = fakeClient({ ...signedInAsAsha, list: async () => listOut({ count: 1 }) });
    render(<App client={client} />);
    expect(await screen.findByRole("link", { name: "Your list, 1 item" })).toBeTruthy();
  });
});

describe("the list page", () => {
  it("shows each item with its app and price", async () => {
    window.location.hash = "#/list";
    const client = fakeClient({
      ...signedInAsAsha,
      list: async () =>
        listOut({
          count: 2,
          saved_total_paise: 4000,
          items: [listItem(), listItem({ id: 2, name: "Cola", platform: "Zomato", available: false })],
        }),
    });
    render(<App client={client} />);
    expect(await screen.findByText("Lay's Classic Salted")).toBeTruthy();
    expect(screen.getByText("on Zepto")).toBeTruthy();
    expect(screen.getByText("on Zomato, not available there right now")).toBeTruthy();
    expect(screen.getAllByText("2 \u00d7 \u20b920.00").length).toBeGreaterThan(0);
    expect(screen.getByText("Saved total")).toBeTruthy();
  });

  it("invites the person to add items when the list is empty", async () => {
    window.location.hash = "#/list";
    render(<App client={fakeClient(signedInAsAsha)} />);
    expect(await screen.findByText(/Nothing here yet/)).toBeTruthy();
  });
});

describe("settings", () => {
  it("saves the card, memberships and theme, and applies the theme", async () => {
    const saved: SettingsRequest[] = [];
    const client = fakeClient({
      ...signedInAsAsha,
      saveSettings: async (body) => {
        saved.push(body);
        return userOut({
          display_name: body.display_name,
          theme: body.theme as UserOut["theme"],
          bank: body.bank ?? null,
          memberships: body.memberships ?? [],
          first_order: body.first_order,
        });
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("link", { name: "Settings", hidden: true }));
    fill("Your name", "Asha K");
    fireEvent.click(screen.getByLabelText("Dark"));
    fill("Bank", "hdfc");
    fireEvent.click(screen.getByLabelText("Swiggy"));
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Changes saved")).toBeTruthy();
    expect(saved).toEqual([
      { display_name: "Asha K", theme: "dark", bank: "hdfc", memberships: ["swiggy"], first_order: false },
    ]);
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("shows the server's message when saving fails", async () => {
    const client = fakeClient({
      ...signedInAsAsha,
      saveSettings: async () => {
        throw new ApiError(422, "membership names are too long");
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("link", { name: "Settings", hidden: true }));
    fireEvent.click(await screen.findByRole("button", { name: "Save changes" }));
    expect((await screen.findByRole("alert")).textContent).toBe("membership names are too long");
  });

  it("deletes the account only after the password is typed", async () => {
    const sent: unknown[] = [];
    const client = fakeClient({
      ...signedInAsAsha,
      deleteAccount: async (body) => {
        sent.push(body);
        return { status: "deleted" };
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("link", { name: "Settings", hidden: true }));
    const button = (await screen.findByRole("button", {
      name: "Delete my account",
    })) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fill("Confirm with your password", "correct horse battery");
    fireEvent.click(button);
    expect(await screen.findByText("Welcome back")).toBeTruthy();
    expect(sent).toEqual([{ password: "correct horse battery" }]);
  });

  it("shows the server's message when the password is wrong", async () => {
    const client = fakeClient({
      ...signedInAsAsha,
      deleteAccount: async () => {
        throw new ApiError(403, "wrong password");
      },
    });
    render(<App client={client} />);
    fireEvent.click(await screen.findByRole("link", { name: "Settings", hidden: true }));
    fill("Confirm with your password", "not it");
    fireEvent.click(await screen.findByRole("button", { name: "Delete my account" }));
    expect((await screen.findByRole("alert")).textContent).toBe("wrong password");
  });
});

describe("the bill slip", () => {
  it("totals its lines in whole paise and shows offers as a minus", () => {
    render(
      <Slip
        title="Sample"
        lines={[
          { label: "Chips", paise: 1000 },
          { label: "Offer", paise: -200 },
        ]}
        caption="Synthetic."
      />,
    );
    expect(screen.getByText("\u20b910.00")).toBeTruthy();
    expect(screen.getByText("\u2212\u20b92.00")).toBeTruthy();
    expect(screen.getByText("\u20b98.00")).toBeTruthy();
    expect(screen.getByText("Synthetic.")).toBeTruthy();
  });
});
