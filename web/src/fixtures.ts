// Test data and a fake client. Not imported by the app, so it is never bundled.
import type { Client } from "./api/client";
import type { CompareResponse, ListItemOut, ListOut, PlatformOut, UserOut } from "./api/types";

export function platformOut(over: Partial<PlatformOut> = {}): PlatformOut {
  return {
    platform: "Alpha",
    synthetic: true,
    complete: true,
    discounts: [],
    fees: [],
    missing: [],
    skipped_offers: [],
    total_paise: 10000,
    items_subtotal_paise: 10000,
    fees_total_paise: 0,
    discounts_total_paise: 0,
    ...over,
  };
}

export function comparison(over: Partial<CompareResponse> = {}): CompareResponse {
  return { status: "done", options: [], ranking: [], warnings: [], ...over };
}

export function userOut(over: Partial<UserOut> = {}): UserOut {
  return {
    id: 1,
    email: "asha@example.com",
    display_name: "Asha",
    theme: "system",
    bank: null,
    memberships: [],
    first_order: false,
    ...over,
  };
}

export function listItem(over: Partial<ListItemOut> = {}): ListItemOut {
  return {
    id: 1,
    product_id: "p1",
    name: "Lay's Classic Salted",
    size_label: "52 g",
    platform: "Zepto",
    price_paise: 2000,
    quantity: 2,
    line_total_paise: 4000,
    current_price_paise: 2000,
    available: true,
    ...over,
  };
}

export function listOut(over: Partial<ListOut> = {}): ListOut {
  return { synthetic: true, items: [], count: 0, saved_total_paise: 0, ...over };
}

export function fakeClient(over: Partial<Client> = {}): Client {
  const unexpected = (name: string) => () => Promise.reject(new Error(`unexpected call: ${name}`));
  return {
    platforms: unexpected("platforms"),
    compare: unexpected("compare"),
    answer: unexpected("answer"),
    history: unexpected("history"),
    historyItem: unexpected("historyItem"),
    me: async () => ({ enabled: false, user: null }),
    signup: unexpected("signup"),
    login: unexpected("login"),
    logout: unexpected("logout"),
    saveSettings: unexpected("saveSettings"),
    deleteAccount: unexpected("deleteAccount"),
    list: async () => listOut(),
    ...over,
  } as Client;
}
