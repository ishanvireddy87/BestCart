import { useCallback, useEffect, useState, type CSSProperties } from "react";

import type { Client } from "../api/client";
import type { CatalogOut, ProductSummary } from "../api/types";
import { formatPaise } from "../money";
import { href, type Route } from "../route";
import { SECTIONS } from "../sections";
import type { Session } from "../session";
import { errorMessage } from "../view";
import { CompareDialog } from "./CompareDialog";

interface Props {
  client: Client;
  session: Session;
  sectionId: string | null;
  go: (route: Route, arg?: string) => void;
  onListChanged: () => void;
}

type State =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "ready"; catalog: CatalogOut };

function toneOf(id: string): CSSProperties {
  const look = SECTIONS.find((section) => section.id === id);
  return { "--tone": look?.tone ?? "#1e7f4f" } as CSSProperties;
}

export function AislePage({ client, session, sectionId, go, onListChanged }: Props) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [open, setOpen] = useState<ProductSummary | null>(null);
  const close = useCallback(() => setOpen(null), []);

  useEffect(() => {
    let current = true;
    client
      .catalog()
      .then((catalog) => {
        if (current) setState({ kind: "ready", catalog });
      })
      .catch((failure: unknown) => {
        if (current) setState({ kind: "failed", message: errorMessage(failure) });
      });
    return () => {
      current = false;
    };
  }, [client]);

  if (state.kind === "failed") return <p role="alert">{state.message}</p>;
  if (state.kind === "loading") return <p role="status">Loading the aisles&hellip;</p>;

  const { catalog } = state;
  const section =
    sectionId === null
      ? catalog.sections[0]
      : catalog.sections.find((candidate) => candidate.id === sectionId);
  const look = SECTIONS.find((candidate) => candidate.id === section?.id);

  return (
    <div className="aisle-page">
      <nav className="aisle-nav" aria-label="Aisles">
        {catalog.sections.map((item) => (
          <a
            key={item.id}
            href={href("aisle", item.id)}
            aria-current={item.id === section?.id ? "page" : undefined}
            style={toneOf(item.id)}
            onClick={(event) => {
              event.preventDefault();
              go("aisle", item.id);
            }}
          >
            <span aria-hidden="true">{SECTIONS.find((s) => s.id === item.id)?.icon}</span>
            {item.name}
          </a>
        ))}
      </nav>

      {section === undefined ? (
        <p role="alert">That aisle does not exist.</p>
      ) : (
        <>
          <div className="page-head aisle-head" style={toneOf(section.id)}>
            <h1>
              <span aria-hidden="true">{look?.icon}</span>
              {section.name}
            </h1>
          </div>
          {catalog.synthetic && (
            <p className="banner banner-synthetic">
              Synthetic prices. These are not real prices, and the totals are not real savings.
            </p>
          )}
          <ul className="products">
            {section.products.map((product) => (
              <li key={product.id} className="product">
                <div>
                  <strong>{product.name}</strong> <span className="muted">{product.size_label}</span>
                </div>
                <p className="product-price">
                  {product.from_price_paise != null
                    ? `from ${formatPaise(product.from_price_paise)} on ${product.cheapest_platform}`
                    : "Not available right now"}
                </p>
                <button
                  type="button"
                  aria-label={`Compare and add ${product.name} ${product.size_label}`}
                  onClick={() => setOpen(product)}
                >
                  Compare and add
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {open && (
        <CompareDialog
          client={client}
          session={session}
          product={open}
          go={go}
          onClose={close}
          onListChanged={onListChanged}
        />
      )}
    </div>
  );
}
