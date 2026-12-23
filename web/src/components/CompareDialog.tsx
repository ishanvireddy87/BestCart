import { useEffect, useRef, useState } from "react";

import type { Client } from "../api/client";
import type { ProductCompareOut, ProductSummary } from "../api/types";
import { formatPaise } from "../money";
import type { Route } from "../route";
import type { Session } from "../session";
import { errorMessage } from "../view";

const MAX_QUANTITY = 20;

interface Props {
  client: Client;
  session: Session;
  product: ProductSummary;
  go: (route: Route) => void;
  onClose: () => void;
  onListChanged: () => void;
}

/** One product's price on every app, before it goes on the list. */
export function CompareDialog({ client, session, product, go, onClose, onListChanged }: Props) {
  const [data, setData] = useState<ProductCompareOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [adding, setAdding] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [addError, setAddError] = useState<string | null>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const user = session.status === "ready" ? session.user : null;
  const accountsOn = session.status === "ready" && session.enabled;

  useEffect(() => {
    let current = true;
    client
      .productCompare(product.id)
      .then((result) => {
        if (current) setData(result);
      })
      .catch((failure: unknown) => {
        if (current) setError(errorMessage(failure));
      });
    return () => {
      current = false;
    };
  }, [client, product.id]);

  useEffect(() => {
    closeButton.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function changeQuantity(value: string) {
    const whole = Math.trunc(Number(value)) || 1;
    setQuantity(Math.min(MAX_QUANTITY, Math.max(1, whole)));
  }

  async function add(platform: string) {
    setAdding(platform);
    setAddError(null);
    setAdded(null);
    try {
      await client.addItem({ product_id: product.id, platform, quantity });
      setAdded(`Added to your list on ${platform}.`);
      onListChanged();
    } catch (failure) {
      setAddError(errorMessage(failure));
    } finally {
      setAdding(null);
    }
  }

  return (
    <div
      className="overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="compare-title">
        <div className="dialog-head">
          <h2 id="compare-title">
            {product.name} <span className="muted">{product.size_label}</span>
          </h2>
          <button type="button" className="ghost" ref={closeButton} onClick={onClose}>
            Close
          </button>
        </div>

        {error && <p role="alert">{error}</p>}
        {!error && data === null && <p role="status">Comparing prices&hellip;</p>}

        {data && (
          <>
            {data.prices.some((price) => price.synthetic) && (
              <p className="banner banner-synthetic">
                Synthetic prices. These are not real prices, and the totals are not real savings.
              </p>
            )}
            <ul className="price-rows">
              {data.prices.map((price) => (
                <li
                  key={price.listing_id}
                  className={price.cheapest ? "price-row price-best" : "price-row"}
                >
                  <span className="price-name">{price.platform}</span>
                  <span className="price-amount">
                    {price.available ? formatPaise(price.price_paise) : "Not available right now"}
                  </span>
                  <span className="price-tag">
                    {price.available
                      ? price.cheapest
                        ? "Cheapest"
                        : `${formatPaise(price.extra_paise ?? 0)} more`
                      : ""}
                  </span>
                  {price.available && user && (
                    <button
                      type="button"
                      aria-label={`Add to list on ${price.platform}`}
                      disabled={adding !== null}
                      onClick={() => void add(price.platform)}
                    >
                      Add
                    </button>
                  )}
                </li>
              ))}
            </ul>

            {user && (
              <div className="field qty">
                <label htmlFor="quantity">Quantity</label>
                <input
                  id="quantity"
                  type="number"
                  min={1}
                  max={MAX_QUANTITY}
                  step={1}
                  value={quantity}
                  onChange={(event) => changeQuantity(event.target.value)}
                />
              </div>
            )}
            {added && <p role="status">{added}</p>}
            {addError && <p role="alert">{addError}</p>}

            {!user && accountsOn && (
              <div className="gate-note">
                <p>Sign in to add this to a list.</p>
                <div className="actions">
                  <button type="button" onClick={() => go("signin")}>
                    Sign in
                  </button>
                  <button type="button" className="ghost" onClick={() => go("signup")}>
                    Create account
                  </button>
                </div>
              </div>
            )}
            {!accountsOn && session.status === "ready" && (
              <p className="note">Lists need accounts. This server is running without them.</p>
            )}
            <p className="note">
              These are item prices. Delivery, fees and offers are counted when you check your list.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
