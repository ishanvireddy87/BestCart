import type { CSSProperties } from "react";

import type { UserOut } from "../api/types";
import type { Route } from "../route";
import { SECTIONS } from "../sections";
import { displayName } from "../session";

interface Props {
  user: UserOut | null;
  go: (route: Route, arg?: string) => void;
}

/** The select page: two ways to start, then every grocery section. */
export function HomeScreen({ user, go }: Props) {
  function toAisles() {
    document.getElementById("aisles")?.scrollIntoView?.({ behavior: "smooth" });
  }

  return (
    <div className="home">
      <section className="hero">
        <p className="hello">{user ? `Hi ${displayName(user)}` : "Welcome to BestCart"}</p>
        <h1>What are you shopping for?</h1>
        <p className="lede">
          Every total counts delivery, fees and offers, so you see what you would really pay.
        </p>
      </section>

      <div className="paths">
        <button type="button" className="path path-compare" onClick={() => go("compare")}>
          <span className="path-icon" aria-hidden="true">
            {"\u{1F9FE}"}
          </span>
          <strong>Compare a request</strong>
          <span>Type what you want and see which app costs least.</span>
        </button>
        <button type="button" className="path path-shop" onClick={toAisles}>
          <span className="path-icon" aria-hidden="true">
            {"\u{1F6D2}"}
          </span>
          <strong>Shop by aisle</strong>
          <span>Browse chips, chocolates, dairy and more.</span>
        </button>
      </div>

      <section aria-labelledby="aisles-title">
        <div className="aisles-head">
          <h2 id="aisles-title">Browse by aisle</h2>
          <p className="note">
            Pick an aisle, compare the price on every app, then add it to your list.
          </p>
        </div>
        <ul className="aisles" id="aisles">
          {SECTIONS.map((section) => (
            <li key={section.id}>
              <button
                type="button"
                className="aisle"
                style={{ "--tone": section.tone } as CSSProperties}
                onClick={() => go("aisle", section.id)}
              >
                <span className="aisle-icon" aria-hidden="true">
                  {section.icon}
                </span>
                <span className="aisle-name">{section.name}</span>
                <small>See products</small>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
