import { useState } from "react";

import type { Client } from "../api/client";
import type { ChangeItemRequest, ListItemOut, PlatformPriceOut } from "../api/types";
import { formatPaise } from "../money";
import { errorMessage } from "../view";

const MAX_QUANTITY = 20;

interface Props {
  item: ListItemOut;
  client: Client;
  busy: boolean;
  onChange: (id: number, body: ChangeItemRequest) => Promise<void>;
  onRemove: (id: number) => Promise<void>;
}

/** One saved item: its app, price and quantity, with the controls to change them. */
export function ListRow({ item, client, busy, onChange, onRemove }: Props) {
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState<PlatformPriceOut[] | null>(null);
  const [optionsError, setOptionsError] = useState<string | null>(null);

  async function openMove() {
    setOpen(true);
    setOptions(null);
    setOptionsError(null);
    try {
      const data = await client.productCompare(item.product_id);
      setOptions(data.prices.filter((p) => p.available && p.platform !== item.platform));
    } catch (failure) {
      setOptionsError(errorMessage(failure));
    }
  }

  async function move(platform: string) {
    await onChange(item.id, { platform });
    setOpen(false);
  }

  const today = item.current_price_paise;

  return (
    <li className="list-row">
      <div className="list-main">
        <div>
          <strong>{item.name}</strong> <span className="muted">{item.size_label}</span>
          <small>
            {item.available
              ? `on ${item.platform}`
              : `on ${item.platform}, not available there right now`}
          </small>
          {item.available && today != null && today !== item.price_paise && (
            <small>{`Today ${formatPaise(today)}`}</small>
          )}
        </div>
        <div className="row-actions">
          <div className="stepper" role="group" aria-label={`Quantity of ${item.name}`}>
            <button
              type="button"
              className="ghost"
              aria-label={`Decrease quantity of ${item.name}`}
              disabled={busy || item.quantity <= 1}
              onClick={() => void onChange(item.id, { quantity: item.quantity - 1 })}
            >
              {"\u2212"}
            </button>
            <span className="stepper-value" aria-live="polite">
              {item.quantity}
            </span>
            <button
              type="button"
              className="ghost"
              aria-label={`Increase quantity of ${item.name}`}
              disabled={busy || item.quantity >= MAX_QUANTITY}
              onClick={() => void onChange(item.id, { quantity: item.quantity + 1 })}
            >
              +
            </button>
          </div>
          <button
            type="button"
            className="ghost"
            aria-label={`Change app for ${item.name}`}
            disabled={busy}
            onClick={() => void openMove()}
          >
            Change app
          </button>
          <button
            type="button"
            className="link"
            aria-label={`Remove ${item.name}`}
            disabled={busy}
            onClick={() => void onRemove(item.id)}
          >
            Remove
          </button>
        </div>
      </div>

      <div className="list-amount">
        <span>{`${item.quantity} \u00d7 ${formatPaise(item.price_paise)}`}</span>
        <strong>{formatPaise(item.line_total_paise)}</strong>
      </div>

      {open && (
        <div className="move">
          {optionsError && <p role="alert">{optionsError}</p>}
          {!optionsError && options === null && <p role="status">Checking other apps&hellip;</p>}
          {options && options.length === 0 && (
            <p className="note">Not available on another app right now.</p>
          )}
          {options && options.length > 0 && (
            <div className="move-options">
              <span>Move to</span>
              {options.map((option) => (
                <button
                  key={option.listing_id}
                  type="button"
                  className="ghost"
                  aria-label={`Move ${item.name} to ${option.platform}`}
                  disabled={busy}
                  onClick={() => void move(option.platform)}
                >
                  {`${option.platform} ${formatPaise(option.price_paise)}`}
                </button>
              ))}
            </div>
          )}
          <button type="button" className="link" onClick={() => setOpen(false)}>
            Cancel
          </button>
        </div>
      )}
    </li>
  );
}
