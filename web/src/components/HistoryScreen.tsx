import { useEffect, useState } from "react";

import type { Client } from "../api/client";
import type { ComparisonRecord } from "../api/types";
import { formatPaise } from "../money";
import { cheapestOf, errorMessage, isPriced, unpricedReason } from "../view";
import { Badge } from "./Badge";

export function HistoryScreen({ client }: { client: Client }) {
  const [items, setItems] = useState<ComparisonRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<ComparisonRecord | null>(null);

  useEffect(() => {
    client
      .history()
      .then(setItems)
      .catch((failure: unknown) => setError(errorMessage(failure)));
  }, [client]);

  if (error) return <p role="alert">{error}</p>;
  if (items === null) return <p role="status">Loading history&hellip;</p>;
  if (items.length === 0) return <p>No comparisons yet.</p>;

  return (
    <div>
      <ul className="history">
        {items.map((item) => {
          const best = cheapestOf(item.platforms);
          return (
            <li key={item.id ?? item.request_text} className="history-item">
              <div>
                <strong>{item.request_text}</strong>
                <small>
                  {item.as_of}
                  {best && ` \u00b7 Cheapest: ${best[0]} ${formatPaise(best[1])}`}
                </small>
              </div>
              <button type="button" className="ghost" onClick={() => setSelected(item)}>
                View
              </button>
            </li>
          );
        })}
      </ul>

      {selected && (
        <section className="detail">
          <h2>{selected.request_text}</h2>
          <ul className="rows">
            {selected.platforms.map((platform) => (
              <li key={platform.platform} className="row">
                <span>
                  {platform.platform} <Badge synthetic={platform.synthetic} />
                  {!isPriced(platform) && <small>{unpricedReason(platform)}</small>}
                </span>
                <span>{isPriced(platform) ? formatPaise(platform.total_paise) : "Not priced"}</span>
              </li>
            ))}
          </ul>
          {selected.explanation && <p>{selected.explanation}</p>}
          {selected.warnings.length > 0 && (
            <ul className="warnings">
              {selected.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
