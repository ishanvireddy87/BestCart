import { useState } from "react";

import type { Client } from "../api/client";
import type { UserOut } from "../api/types";
import { errorMessage } from "../view";
import { Slip } from "./Slip";

type Mode = "signin" | "signup";

interface Props {
  client: Client;
  mode: Mode;
  onAuthed: (user: UserOut) => void;
  onSwitch: (mode: Mode) => void;
  onGuest?: () => void;
}

const SAMPLE = [
  { label: "Chips x2", paise: 4000 },
  { label: "Cola 750 ml", paise: 3800 },
  { label: "Delivery", paise: 3000 },
  { label: "Platform fee", paise: 500 },
  { label: "Bank offer", paise: -1500 },
];

export function AuthScreen({ client, mode, onAuthed, onSwitch, onGuest }: Props) {
  const signup = mode === "signup";
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const user = signup
        ? await client.signup({ email: email.trim(), password, display_name: name.trim() })
        : await client.login({ email: email.trim(), password });
      onAuthed(user);
    } catch (failure) {
      setError(errorMessage(failure));
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <section className="auth-form">
        <h1>{signup ? "Create your account" : "Welcome back"}</h1>
        <p className="lede">
          {signup
            ? "Save a list, keep your comparison history, and set the card and memberships used for estimates."
            : "Sign in to open your list, your history and your settings."}
        </p>
        <form onSubmit={submit} className="stack">
          {signup && (
            <div className="field">
              <label htmlFor="name">Your name</label>
              <input
                id="name"
                type="text"
                autoComplete="name"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
          )}
          <div className="field">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              autoComplete={signup ? "new-password" : "current-password"}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            {signup && <small>At least 10 characters. A few words in a row works well.</small>}
          </div>
          {error && <p role="alert">{error}</p>}
          <button type="submit" disabled={busy}>
            {signup ? "Create account" : "Sign in"}
          </button>
        </form>
        <p className="switch">
          {signup ? "Already have an account? " : "New to BestCart? "}
          <button
            type="button"
            className="link"
            onClick={() => onSwitch(signup ? "signin" : "signup")}
          >
            {signup ? "Sign in instead" : "Create an account"}
          </button>
        </p>
        {onGuest && (
          <p className="guest-row">
            <button type="button" className="link" onClick={onGuest}>
              Continue as guest
            </button>
            <small>Guests can compare prices. Nothing is saved.</small>
          </p>
        )}
      </section>
      <aside className="auth-slip" aria-label="Sample bill">
        <p className="auth-pitch">Know what you will really pay.</p>
        <Slip
          title="Sample bill"
          lines={SAMPLE}
          caption="Synthetic prices, for illustration. Every estimate in BestCart is built like this: items, fees, offers, total."
          print
        />
      </aside>
    </div>
  );
}
