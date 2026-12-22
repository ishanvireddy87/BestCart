// The grocery sections of the synthetic catalog. Ids match data/catalog/catalog.json.
export interface Section {
  id: string;
  name: string;
  icon: string;
  tone: string;
}

export const SECTIONS: readonly Section[] = [
  { id: "chips", name: "Chips", icon: "\u{1F35F}", tone: "#f2b01e" },
  { id: "chocolates", name: "Chocolates", icon: "\u{1F36B}", tone: "#8b4a2b" },
  { id: "drinks", name: "Drinks", icon: "\u{1F964}", tone: "#1f8fd1" },
  { id: "dairy", name: "Dairy", icon: "\u{1F95B}", tone: "#5b7db1" },
  { id: "ice-cream", name: "Ice cream", icon: "\u{1F366}", tone: "#e56b9a" },
  { id: "breakfast", name: "Breakfast", icon: "\u{1F963}", tone: "#e8742a" },
  { id: "staples", name: "Staples", icon: "\u{1F33E}", tone: "#7a9a2f" },
  { id: "biscuits", name: "Biscuits", icon: "\u{1F36A}", tone: "#a8703a" },
];
