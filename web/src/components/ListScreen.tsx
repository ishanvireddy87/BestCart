import { useEffect, useState } from "react";

import type { Client } from "../api/client";
import type { ChangeItemRequest, CheckoutOut, ListOut } from "../api/types";
import { formatPaise } from "../money";
import type { Route } from "../route";
import type { Session } from "../session";
import { errorMessage } from "../view";
import { CheckPanel } from "./CheckPanel";
import { Gate } from "./Gate";
import { ListRow } from "./ListRow";

interface Props {
  client: Client;
  session: Session;
  go: (route: Route) => void;
  onListChanged?: () => void;
}

export function ListScreen({ client, session, go, onListChanged }: Props) {
  const [list, setList] = useState<ListOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [check, setCheck] = useState<CheckoutOut | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const user = session.status === "ready" ? session.user : null;

  useEffect(() => {
    if (!user) return;
    let current = true;
    client
      .list()
      .then((next) => {
        if (current) setList(next);
      })
      .catch((failure: unknown) => {
        if (current) setError(errorMessage(failure));
      });
    return () => {
      current = false;
    };
  }, [client, user]);

  /** Runs a change, then reloads the list, the cart icon and an open check. */
  async function run(task: () => Promise<unknown>): Promise<void> {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    const recheck = check !== null;
    try {
      await task();
      const next = await client.list();
      setList(next);
      onListChanged?.();
      if (next.items.length === 0) setCheck(null);
      else if (recheck) setCheck(await client.checkout());
    } catch (failure) {
      setActionError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  const change = (id: number, body: ChangeItemRequest) => run(() => client.changeItem(id, body));
  const remove = (id: number) => run(() => client.removeItem(id));

  async function checkList() {
    if (checking) return;
    setChecking(true);
    setActionError(null);
    try {
      setCheck(await client.checkout());
    } catch (failure) {
      setActionError(errorMessage(failure));
    } finally {
      setChecking(false);
    }
  }

  if (session.status === "loading") return <p role="status">Loading&hellip;</p>;
  if (!session.enabled) {
    return (
      <Gate
        title="Lists need accounts"
        body="This server is running without accounts, so a list cannot be saved."
      />
    );
  }
  if (!user) {
    return (
      <Gate
        title="Sign in to save a list"
        body="You can compare prices as a guest. Sign in to keep a list of what you want to buy, with the app each item is for."
        go={go}
      />
    );
  }
  if (error) return <p role="alert">{error}</p>;
  if (list === null) return <p role="status">Loading your list&hellip;</p>;

  const apps = new Set(list.items.map((item) => item.platform));

  return (
    <section className="narrow">
      <div className="page-head">
        <h1>Your list</h1>
      </div>
      {actionError && <p role="alert">{actionError}</p>}
      {list.items.length === 0 ? (
        <p>
          Nothing here yet. Items you add will show up with the app each one is for.{" "}
          <button type="button" className="link" onClick={() => go("aisle")}>
            Browse the aisles
          </button>
        </p>
      ) : (
        <>
          <ul className="list-rows">
            {list.items.map((item) => (
              <ListRow
                key={item.id}
                item={item}
                client={client}
                busy={busy}
                onChange={change}
                onRemove={remove}
              />
            ))}
          </ul>
          {apps.size > 1 && (
            <p className="note mixed">
              Your items are spread across {apps.size} apps. Check your list to see what each app
              would cost.
            </p>
          )}
          <p className="list-total">
            <span>Saved total</span>
            <span>{formatPaise(list.saved_total_paise)}</span>
          </p>
          <p className="note">Prices are the ones saved when each item was added.</p>
          <div className="check-action">
            <button type="button" disabled={checking || busy} onClick={() => void checkList()}>
              {checking ? "Checking\u2026" : "Check my list"}
            </button>
          </div>
          {check && <CheckPanel result={check} go={go} />}
        </>
      )}
      {list.synthetic && (
        <p className="banner banner-synthetic">
          Synthetic prices. These are not real prices, and the totals are not real savings.
        </p>
      )}
    </section>
  );
}
