import { useEffect, useState } from "react";

import { createClient } from "./api/client";
import type { PlatformInfo } from "./api/types";

const api = createClient();

export function App() {
  const [platforms, setPlatforms] = useState<PlatformInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .platforms()
      .then(setPlatforms)
      .catch((failure: unknown) =>
        setError(failure instanceof Error ? failure.message : "request failed"),
      );
  }, []);

  return (
    <main>
      <h1>BestCart</h1>
      <p>Which app is really cheapest once fees and offers are counted?</p>
      {error && <p role="alert">Could not reach the API: {error}</p>}
      {platforms && (
        <ul>
          {platforms.map((platform) => (
            <li key={platform.platform}>
              {platform.platform}
              <span className="badge">{platform.synthetic ? "synthetic" : "live"}</span>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
