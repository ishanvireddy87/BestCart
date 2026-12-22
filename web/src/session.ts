import type { UserOut } from "./api/types";

export type Theme = "system" | "light" | "dark";

export type Session =
  | { status: "loading" }
  | { status: "ready"; enabled: boolean; user: UserOut | null };

export function asTheme(value: string): Theme {
  return value === "light" || value === "dark" ? value : "system";
}

/** "system" removes the override, so the operating system's setting decides. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

export function displayName(user: UserOut): string {
  return user.display_name.trim() || user.email;
}
