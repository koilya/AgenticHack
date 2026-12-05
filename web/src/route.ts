// Hash routes, so the API can serve index.html for every path and reloads keep the screen.
import { useEffect, useState } from "react";

export type NonprofitPage = "profile" | "outreach" | "events";
const NONPROFIT_PAGES: NonprofitPage[] = ["profile", "outreach", "events"];

export type Route =
  | { area: "home" }
  | { area: "signup"; role: "nonprofit" | "giver" }
  | { area: "giver"; id: string }
  | { area: "nonprofit"; id: string; page: NonprofitPage }
  | { area: "attack" }
  | { area: "ledger" };

export function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  switch (parts[0]) {
    case "giver":
      return parts[1] ? { area: "giver", id: parts[1] } : { area: "home" };
    case "nonprofit":
      return parts[1]
        ? {
            area: "nonprofit",
            id: parts[1],
            page: NONPROFIT_PAGES.find((p) => p === parts[2]) ?? "profile",
          }
        : { area: "home" };
    case "attack":
      return { area: "attack" };
    case "ledger":
      return { area: "ledger" };
    case "signup":
      return parts[1] === "giver" || parts[1] === "nonprofit" ? { area: "signup", role: parts[1] } : { area: "home" };
    default:
      return { area: "home" };
  }
}

export function href(route: Route): string {
  switch (route.area) {
    case "home":
      return "#/";
    case "signup":
      return `#/signup/${route.role}`;
    case "giver":
      return `#/giver/${route.id}`;
    case "nonprofit":
      return `#/nonprofit/${route.id}/${route.page}`;
    case "attack":
      return "#/attack";
    case "ledger":
      return "#/ledger";
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const update = () => {
      setRoute(parse(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}
