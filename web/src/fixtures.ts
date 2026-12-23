// Test data and a fake client. Not imported by the app, so it is never bundled.
import type { Client } from "./api/client";
import type {
  CatalogOut,
  CompareResponse,
  ListItemOut,
  ListOut,
  PlatformOut,
  PlatformPriceOut,
  ProductCompareOut,
  ProductSummary,
  UserOut,
} from "./api/types";

// Test objects are built from complete defaults plus overrides.
function make<T>(base: object, over: object): T {
  return { ...base, ...over } as T;
}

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

export function productSummary(over: Partial<ProductSummary> = {}): ProductSummary {
  return make<ProductSummary>(
    {
      id: "lays-classic-salted-52-g",
      name: "Lay's Classic Salted",
      brand: "Lay's",
      size_label: "52 g",
      section: "chips",
      from_price_paise: 1800,
      cheapest_platform: "Zepto",
      available_on: 2,
    },
    over,
  );
}

export function priceOut(over: Partial<PlatformPriceOut> = {}): PlatformPriceOut {
  return make<PlatformPriceOut>(
    {
      platform: "Zepto",
      listing_id: "cat-zpt-lays-classic-salted-52-g",
      price_paise: 1800,
      available: true,
      extra_paise: 0,
      cheapest: true,
      synthetic: true,
    },
    over,
  );
}

export function productCompare(over: Partial<ProductCompareOut> = {}): ProductCompareOut {
  return make<ProductCompareOut>(
    {
      product: productSummary(),
      prices: [
        priceOut(),
        priceOut({
          platform: "Swiggy",
          listing_id: "cat-swg-lays-classic-salted-52-g",
          price_paise: 2000,
          extra_paise: 200,
          cheapest: false,
        }),
        priceOut({
          platform: "Zomato",
          listing_id: "cat-zmt-lays-classic-salted-52-g",
          price_paise: 2200,
          available: false,
          extra_paise: null,
          cheapest: false,
        }),
      ],
    },
    over,
  );
}

export function catalogOut(over: Partial<CatalogOut> = {}): CatalogOut {
  return make<CatalogOut>(
    {
      synthetic: true,
      note: "Synthetic prices for demonstration.",
      sections: [
        { id: "chips", name: "Chips", products: [productSummary()] },
        {
          id: "dairy",
          name: "Dairy",
          products: [
            productSummary({
              id: "amul-taaza-milk-500-ml",
              name: "Amul Taaza Milk",
              brand: "Amul",
              size_label: "500 ml",
              section: "dairy",
              from_price_paise: 3000,
              cheapest_platform: "Swiggy",
            }),
          ],
        },
      ],
    },
    over,
  );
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
    catalog: unexpected("catalog"),
    productCompare: unexpected("productCompare"),
    list: async () => listOut(),
    addItem: unexpected("addItem"),
    changeItem: unexpected("changeItem"),
    removeItem: unexpected("removeItem"),
    checkout: unexpected("checkout"),
    ...over,
  } as Client;
}
