import { useCallback, useEffect, useState } from "react";

import { createClient, type Client } from "./api/client";
import type { UserOut } from "./api/types";
import { AislePage } from "./components/AislePage";
import { AuthScreen } from "./components/AuthScreen";
import { CompareScreen } from "./components/CompareScreen";
import { Gate } from "./components/Gate";
import { HistoryScreen } from "./components/HistoryScreen";
import { HomeScreen } from "./components/HomeScreen";
import { ListScreen } from "./components/ListScreen";
import { SettingsScreen } from "./components/SettingsScreen";
import { Shell } from "./components/Shell";
import { useRoute, type Route } from "./route";
import { applyTheme, asTheme, type Session } from "./session";

const defaultClient = createClient();

export function App({ client = defaultClient }: { client?: Client }) {
  const [route, go, arg] = useRoute();
  const [session, setSession] = useState<Session>({ status: "loading" });
  const [guest, setGuest] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const user = session.status === "ready" ? session.user : null;

  // With accounts on, the first page is sign-in until the visitor signs in or chooses guest.
  const landing =
    session.status === "ready" && session.enabled && !user && !guest && route === "home";
  const view: Route = landing ? "signin" : route;

  const refreshCart = useCallback(() => {
    client
      .list()
      .then((list) => setCartCount(list.count))
      .catch(() => undefined);
  }, [client]);

  useEffect(() => {
    let current = true;
    client
      .me()
      .then((me) => {
        if (current) setSession({ status: "ready", enabled: me.enabled, user: me.user ?? null });
      })
      .catch(() => {
        if (current) setSession({ status: "ready", enabled: false, user: null });
      });
    return () => {
      current = false;
    };
  }, [client]);

  useEffect(() => {
    applyTheme(user ? asTheme(user.theme) : "system");
  }, [user]);

  useEffect(() => {
    if (!user) {
      setCartCount(0);
      return;
    }
    refreshCart();
  }, [user, refreshCart]);

  useEffect(() => {
    if (user && (route === "signin" || route === "signup")) go("home");
  }, [user, route, go]);

  function signedIn(next: UserOut) {
    setSession({ status: "ready", enabled: true, user: next });
    setGuest(false);
    go("home");
  }

  function updated(next: UserOut) {
    setSession({ status: "ready", enabled: true, user: next });
  }

  function signedOut() {
    setSession({ status: "ready", enabled: true, user: null });
    setGuest(false);
    go("home");
  }

  function signOut() {
    void client
      .logout()
      .catch(() => undefined)
      .then(signedOut);
  }

  function continueAsGuest() {
    setGuest(true);
    go("home");
  }

  function settingsPage() {
    if (session.status === "loading") return <p role="status">Loading&hellip;</p>;
    if (!session.enabled) {
      return (
        <Gate
          title="Settings need accounts"
          body="This server is running without accounts, so there is nothing to save."
        />
      );
    }
    if (!user) {
      return (
        <Gate
          title="Sign in to change settings"
          body="Your card, memberships and theme are saved to your account."
          go={go}
        />
      );
    }
    return <SettingsScreen client={client} user={user} onSaved={updated} onDeleted={signedOut} />;
  }

  function historyPage() {
    if (session.status === "loading") return <p role="status">Loading&hellip;</p>;
    if (session.enabled && !session.user) {
      return (
        <Gate
          title="Sign in to keep a history"
          body="Comparisons are saved to your account, so you can come back to them later."
          go={go}
        />
      );
    }
    return (
      <div className="narrow">
        <div className="page-head">
          <h1>History</h1>
        </div>
        <HistoryScreen client={client} />
      </div>
    );
  }

  const authMode = view === "signin" || view === "signup" ? view : null;

  return (
    <Shell
      route={view}
      session={session}
      cartCount={cartCount}
      go={go}
      onSignOut={signOut}
      bare={authMode !== null && !user}
    >
      <div hidden={view !== "compare"} className="narrow">
        <div className="page-head">
          <h1>Which app is really cheapest?</h1>
          <p>
            Delivery, fees and offers are counted, so the total is what you would actually pay.
          </p>
        </div>
        <CompareScreen client={client} />
      </div>
      {view === "home" &&
        (session.status === "loading" ? (
          <p role="status">Loading&hellip;</p>
        ) : (
          <HomeScreen user={user} go={go} />
        ))}
      {view === "aisle" && (
        <AislePage
          client={client}
          session={session}
          sectionId={arg}
          go={go}
          onListChanged={refreshCart}
        />
      )}
      {view === "history" && historyPage()}
      {authMode && !user && (
        <AuthScreen
          client={client}
          mode={authMode}
          onAuthed={signedIn}
          onSwitch={go}
          onGuest={session.status === "ready" ? continueAsGuest : undefined}
        />
      )}
      {view === "settings" && settingsPage()}
      {view === "list" && <ListScreen client={client} session={session} go={go} onListChanged={refreshCart} />}
    </Shell>
  );
}
