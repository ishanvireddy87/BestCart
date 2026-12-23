import { useCallback, useEffect, useState } from "react";

export type Route =
  | "home"
  | "aisle"
  | "compare"
  | "history"
  | "list"
  | "settings"
  | "signin"
  | "signup";

const ROUTES: readonly string[] = [
  "home",
  "aisle",
  "compare",
  "history",
  "list",
  "settings",
  "signin",
  "signup",
];

export interface Location {
  route: Route;
  /** Only the aisle route carries one: the section id, as in #/aisle/ice-cream. */
  arg: string | null;
}

export function parseLocation(hash: string): Location {
  const [name = "", ...rest] = hash.replace(/^#\/?/, "").split("/");
  const route = ROUTES.includes(name) ? (name as Route) : "home";
  if (route !== "aisle" || rest.length === 0 || rest[0] === "") return { route, arg: null };
  try {
    return { route, arg: decodeURIComponent(rest.join("/")) };
  } catch {
    return { route, arg: null };
  }
}

export function parseHash(hash: string): Route {
  return parseLocation(hash).route;
}

export function href(route: Route, arg?: string): string {
  const base = route === "home" ? "#/" : `#/${route}`;
  return route === "aisle" && arg ? `${base}/${encodeURIComponent(arg)}` : base;
}

export function useRoute(): [Route, (route: Route, arg?: string) => void, string | null] {
  const [location, setLocation] = useState<Location>(() => parseLocation(window.location.hash));

  useEffect(() => {
    const onChange = () => setLocation(parseLocation(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const go = useCallback((next: Route, arg?: string) => {
    const suffix = next === "aisle" && arg ? `/${encodeURIComponent(arg)}` : "";
    window.location.hash = next === "home" ? "" : `/${next}${suffix}`;
    setLocation({ route: next, arg: next === "aisle" && arg ? arg : null });
  }, []);

  return [location.route, go, location.arg];
}
