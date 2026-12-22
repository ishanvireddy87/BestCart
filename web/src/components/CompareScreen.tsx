import { useState } from "react";

import type { Client } from "../api/client";
import type { CompareResponse } from "../api/types";
import { errorMessage } from "../view";
import { Clarify } from "./Clarify";
import { Ranking } from "./Ranking";

const EXAMPLES = [
  "two Lay\u2019s Classic and a 750 ml Coca-Cola, paying with my HDFC card, it\u2019s my first order, I have Swiggy One",
  "Amul Vanilla Ice Cream 500 ml",
  "one Cadbury Dairy Milk Silk 60 g",
];

type View =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "result"; response: CompareResponse }
  | { kind: "failed"; message: string };

export function CompareScreen({ client }: { client: Client }) {
  const [text, setText] = useState("");
  const [view, setView] = useState<View>({ kind: "idle" });
  const busy = view.kind === "loading";

  async function run(task: () => Promise<CompareResponse>) {
    setView({ kind: "loading" });
    try {
      setView({ kind: "result", response: await task() });
    } catch (failure) {
      setView({ kind: "failed", message: errorMessage(failure) });
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const request = text.trim();
    if (request === "" || busy) return;
    void run(() => client.compare({ request_text: request }));
  }

  function answer(response: CompareResponse, choice: string) {
    if (!response.thread_id) {
      setView({ kind: "failed", message: "The server did not send a thread to answer." });
      return;
    }
    const thread = response.thread_id;
    void run(() => client.answer(thread, { answer: choice }));
  }

  return (
    <div>
      <form onSubmit={submit} className="form">
        <label htmlFor="request">Your request</label>
        <textarea
          id="request"
          rows={3}
          value={text}
          placeholder="e.g. Amul Vanilla Ice Cream 500 ml, paying with my HDFC card"
          onChange={(event) => setText(event.target.value)}
        />
        <div className="examples">
          {EXAMPLES.map((example) => (
            <button key={example} type="button" className="ghost" onClick={() => setText(example)}>
              {example}
            </button>
          ))}
        </div>
        <button type="submit" disabled={busy}>
          {busy ? "Comparing\u2026" : "Compare prices"}
        </button>
      </form>

      {view.kind === "loading" && <p role="status">Working on it&hellip;</p>}
      {view.kind === "failed" && <p role="alert">{view.message}</p>}
      {view.kind === "result" && view.response.status === "error" && (
        <p role="alert">{view.response.error ?? "Something went wrong."}</p>
      )}
      {view.kind === "result" && view.response.status === "needs_clarification" && (
        <Clarify
          question={view.response.question ?? "Which did you mean?"}
          options={view.response.options}
          busy={busy}
          onAnswer={(choice) => answer(view.response, choice)}
        />
      )}
      {view.kind === "result" && view.response.status === "done" && (
        <Ranking response={view.response} />
      )}
    </div>
  );
}
