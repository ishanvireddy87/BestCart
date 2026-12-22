import { useEffect, useState } from "react";

import type { Client } from "../api/client";
import type { ListOut } from "../api/types";
import { formatPaise } from "../money";
import type { Route } from "../route";
import type { Session } from "../session";
import { errorMessage } from "../view";
import { Gate } from "./Gate";

interface Props {
  client: Client;
  session: Session;
  go: (route: Route) => void;
}

export function ListScreen({ client, session, go }: Props) {
  const [list, setList] = useState<ListOut | null>(null);
  const [error, setError] = useState<string | null>(null);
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

  return (
    <section className="narrow">
      <div className="page-head">
        <h1>Your list</h1>
      </div>
      {list.items.length === 0 ? (
        <p>Nothing here yet. Items you add will show up with the app each one is for.</p>
      ) : (
        <>
          <ul className="list-rows">
            {list.items.map((item) => (
              <li key={item.id} className="list-row">
                <div>
                  <strong>{item.name}</strong> <span className="muted">{item.size_label}</span>
                  <small>
                    {item.available
                      ? `on ${item.platform}`
                      : `on ${item.platform}, not available there right now`}
                  </small>
                </div>
                <div className="list-amount">
                  <span>{`${item.quantity} \u00d7 ${formatPaise(item.price_paise)}`}</span>
                  <strong>{formatPaise(item.line_total_paise)}</strong>
                </div>
              </li>
            ))}
          </ul>
          <p className="list-total">
            <span>Saved total</span>
            <span>{formatPaise(list.saved_total_paise)}</span>
          </p>
          <p className="note">Prices are the ones saved when each item was added.</p>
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
