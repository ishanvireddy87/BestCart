import { useCallback, useEffect, useState } from "react";

export type Route = "home" | "compare" | "history" | "list" | "settings" | "signin" | "signup";

const ROUTES: readonly string[] = [
  "home",
  "compare",
  "history",
  "list",
  "settings",
  "signin",
  "signup",
];

export function parseHash(hash: string): Route {
  const name = hash.replace(/^#\/?/, "");
  return ROUTES.includes(name) ? (name as Route) : "home";
}

export function href(route: Route): string {
  return route === "home" ? "#/" : `#/${route}`;
}

export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const go = useCallback((next: Route) => {
    window.location.hash = next === "home" ? "" : `/${next}`;
    setRoute(next);
  }, []);

  return [route, go];
}
