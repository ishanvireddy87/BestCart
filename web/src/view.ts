// Pure display logic. Money stays integer paise; nothing here divides or rounds.

export interface Priceable {
  platform: string;
  complete: boolean;
  total_paise?: number | null;
  problem?: string | null;
  missing: string[];
}

export function isPriced<T extends Priceable>(item: T): item is T & { total_paise: number } {
  return item.complete && typeof item.total_paise === "number";
}

function pricedTotals(items: Priceable[]): Array<[string, number]> {
  const totals: Array<[string, number]> = [];
  for (const item of items) {
    if (isPriced(item)) totals.push([item.platform, item.total_paise]);
  }
  return totals;
}

/** For each priced platform, how many paise more it costs than the cheapest one. */
export function extraVersusCheapest(items: Priceable[]): Map<string, number> {
  const totals = pricedTotals(items);
  const extra = new Map<string, number>();
  if (totals.length === 0) return extra;
  const cheapest = Math.min(...totals.map(([, total]) => total));
  for (const [platform, total] of totals) extra.set(platform, total - cheapest);
  return extra;
}

/** Paise between the cheapest and the most expensive priced platform; null with fewer than two. */
export function savingVersusWorst(items: Priceable[]): number | null {
  const totals = pricedTotals(items).map(([, total]) => total);
  if (totals.length < 2) return null;
  return Math.max(...totals) - Math.min(...totals);
}

export function cheapestOf(items: Priceable[]): [string, number] | null {
  let best: [string, number] | null = null;
  for (const entry of pricedTotals(items)) {
    if (best === null || entry[1] < best[1]) best = entry;
  }
  return best;
}

export function unpricedReason(item: Pick<Priceable, "problem" | "missing">): string {
  if (item.problem) return item.problem;
  if (item.missing.length > 0) return `No matching listing for: ${item.missing.join(", ")}`;
  return "Could not be priced.";
}

export function humanize(code: string): string {
  const text = code.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function errorMessage(failure: unknown): string {
  return failure instanceof Error ? failure.message : "request failed";
}
