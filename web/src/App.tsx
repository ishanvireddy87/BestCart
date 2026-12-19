import { useState } from "react";

import { createClient, type Client } from "./api/client";
import { CompareScreen } from "./components/CompareScreen";
import { HistoryScreen } from "./components/HistoryScreen";

const defaultClient = createClient();

export function App({ client = defaultClient }: { client?: Client }) {
  const [tab, setTab] = useState<"compare" | "history">("compare");

  return (
    <main>
      <header>
        <h1>BestCart</h1>
        <p>Which app is really cheapest once fees and offers are counted?</p>
        <nav>
          <button
            type="button"
            className={tab === "compare" ? "tab tab-on" : "tab"}
            onClick={() => setTab("compare")}
          >
            New comparison
          </button>
          <button
            type="button"
            className={tab === "history" ? "tab tab-on" : "tab"}
            onClick={() => setTab("history")}
          >
            History
          </button>
        </nav>
      </header>
      <div hidden={tab !== "compare"}>
        <CompareScreen client={client} />
      </div>
      {tab === "history" && <HistoryScreen client={client} />}
    </main>
  );
}
