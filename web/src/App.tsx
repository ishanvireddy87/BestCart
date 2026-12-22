import { useEffect, useState } from "react";

import { createClient, type Client } from "./api/client";
import type { UserOut } from "./api/types";
import { AuthScreen } from "./components/AuthScreen";
import { CompareScreen } from "./components/CompareScreen";
import { Gate } from "./components/Gate";
import { HistoryScreen } from "./components/HistoryScreen";
import { ListScreen } from "./components/ListScreen";
import { SettingsScreen } from "./components/SettingsScreen";
import { Shell } from "./components/Shell";
import { useRoute } from "./route";
import { applyTheme, asTheme, type Session } from "./session";

const defaultClient = createClient();

export function App({ client = defaultClient }: { client?: Client }) {
  const [route, go] = useRoute();
  const [session, setSession] = useState<Session>({ status: "loading" });
  const [cartCount, setCartCount] = useState(0);
  const user = session.status === "ready" ? session.user : null;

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
    let current = true;
    client
      .list()
      .then((list) => {
        if (current) setCartCount(list.count);
      })
      .catch(() => {
        if (current) setCartCount(0);
      });
    return () => {
      current = false;
    };
  }, [client, user]);

  useEffect(() => {
    if (user && (route === "signin" || route === "signup")) go("compare");
  }, [user, route, go]);

  function signedIn(next: UserOut) {
    setSession({ status: "ready", enabled: true, user: next });
    go("compare");
  }

  function updated(next: UserOut) {
    setSession({ status: "ready", enabled: true, user: next });
  }

  function signedOut() {
    setSession({ status: "ready", enabled: true, user: null });
    go("compare");
  }

  function signOut() {
    void client
      .logout()
      .catch(() => undefined)
      .then(signedOut);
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

  return (
    <Shell route={route} session={session} cartCount={cartCount} go={go} onSignOut={signOut}>
      <div hidden={route !== "compare"} className="narrow">
        <div className="page-head">
          <h1>Which app is really cheapest?</h1>
          <p>
            Delivery, fees and offers are counted, so the total is what you would actually pay.
          </p>
        </div>
        <CompareScreen client={client} />
      </div>
      {route === "history" && historyPage()}
      {(route === "signin" || route === "signup") && !user && (
        <AuthScreen client={client} mode={route} onAuthed={signedIn} onSwitch={go} />
      )}
      {route === "settings" && settingsPage()}
      {route === "list" && <ListScreen client={client} session={session} go={go} />}
    </Shell>
  );
}
