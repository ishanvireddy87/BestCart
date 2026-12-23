// Test data for the list check. Not imported by the app.
import type { CheckoutOut, EstimateOut } from "./api/types";

function make<T>(base: object, over: object): T {
  return { ...base, ...over } as T;
}

export function estimateOut(over: Partial<EstimateOut> = {}): EstimateOut {
  return make<EstimateOut>(
    {
      platform: "Zepto",
      complete: true,
      missing: [],
      problem: null,
      total_paise: 11300,
      items_subtotal_paise: 10000,
      fees_total_paise: 1300,
      discounts_total_paise: 0,
      fees: [],
      discounts: [],
      skipped_offers: [],
      cheapest: true,
      extra_paise: 0,
    },
    over,
  );
}

export function checkoutOut(over: Partial<CheckoutOut> = {}): CheckoutOut {
  return make<CheckoutOut>(
    {
      synthetic: true,
      note: "Synthetic prices for demonstration.",
      alert: "Add items from the same platform",
      same_platform: false,
      message: "Your list is spread across Swiggy and Zepto.",
      list_platforms: ["Swiggy", "Zepto"],
      estimates: [
        estimateOut({ platform: "Swiggy", total_paise: 12000, extra_paise: 700, cheapest: false }),
        estimateOut(),
        estimateOut({
          platform: "Zomato",
          complete: false,
          total_paise: null,
          items_subtotal_paise: null,
          fees_total_paise: null,
          discounts_total_paise: null,
          cheapest: false,
          extra_paise: null,
          missing: ["Cola 750 ml"],
        }),
      ],
      best_platform: "Zepto",
      best_total_paise: 11300,
      settings: { bank: "HDFC", memberships: ["swiggy"], first_order: true },
      warnings: [],
    },
    over,
  );
}
