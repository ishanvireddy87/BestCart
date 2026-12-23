import type { ReactNode } from "react";

import { href, type Route } from "../route";
import { displayName, type Session } from "../session";

interface Props {
  route: Route;
  session: Session;
  cartCount: number;
  go: (route: Route) => void;
  onSignOut: () => void;
  /** The sign-in pages show only the brand, so the first screen stays calm. */
  bare?: boolean;
  children: ReactNode;
}

interface LinkProps {
  to: Route;
  route: Route;
  go: (route: Route) => void;
  className?: string;
  label?: string;
  children: ReactNode;
}

function NavLink({ to, route, go, className, label, children }: LinkProps) {
  return (
    <a
      href={href(to)}
      className={className}
      aria-label={label}
      aria-current={route === to ? "page" : undefined}
      onClick={(event) => {
        event.preventDefault();
        go(to);
      }}
    >
      {children}
    </a>
  );
}

function BagIcon() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false">
      <path
        d="M6 7h12l-1 12H7L6 7Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M9 7a3 3 0 0 1 6 0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Shell({ route, session, cartCount, go, onSignOut, bare = false, children }: Props) {
  const user = session.status === "ready" ? session.user : null;
  const cartLabel = user
    ? `Your list, ${cartCount} ${cartCount === 1 ? "item" : "items"}`
    : "Your list";

  if (bare) {
    return (
      <>
        <header className="bar">
          <NavLink to="home" route={route} go={go} className="brand">
            BestCart
          </NavLink>
        </header>
        <main className="page page-bare">{children}</main>
      </>
    );
  }

  return (
    <>
      <header className="bar">
        <NavLink to="home" route={route} go={go} className="brand">
          BestCart
        </NavLink>
        <nav className="main-nav" aria-label="Main">
          <NavLink to="compare" route={route} go={go}>
            Compare
          </NavLink>
          <NavLink to="aisle" route={route} go={go}>
            Shop
          </NavLink>
          <NavLink to="aisle" route={route} go={go}>
            Shop
          </NavLink>
          <NavLink to="history" route={route} go={go}>
            History
          </NavLink>
        </nav>
        <div className="bar-end">
          <NavLink to="list" route={route} go={go} className="cart" label={cartLabel}>
            <BagIcon />
            {cartCount > 0 && user && (
              <span className="count" aria-hidden="true">
                {cartCount}
              </span>
            )}
          </NavLink>
          {session.status === "ready" &&
            session.enabled &&
            (user ? (
              <details className="account" key={route}>
                <summary>{displayName(user)}</summary>
                <div className="menu">
                  <NavLink to="settings" route={route} go={go}>
                    Settings
                  </NavLink>
                  <button type="button" className="link" onClick={onSignOut}>
                    Sign out
                  </button>
                </div>
              </details>
            ) : (
              <div className="auth-links">
                <NavLink to="signin" route={route} go={go}>
                  Sign in
                </NavLink>
                <NavLink to="signup" route={route} go={go} className="button">
                  Create account
                </NavLink>
              </div>
            ))}
        </div>
      </header>
      <main className="page">{children}</main>
    </>
  );
}
