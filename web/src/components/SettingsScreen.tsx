import { useEffect, useRef, useState } from "react";

import type { Client } from "../api/client";
import type { UserOut } from "../api/types";
import { applyTheme, asTheme, type Theme } from "../session";
import { errorMessage } from "../view";

const MEMBERSHIPS = ["Instamart", "Swiggy", "Toing", "Zepto", "Zomato"];
const BANKS = ["Axis", "HDFC", "ICICI", "IDFC First", "IndusInd", "Kotak", "RBL", "SBI", "Yes Bank"];
const THEMES: Array<[Theme, string]> = [
  ["system", "System"],
  ["light", "Light"],
  ["dark", "Dark"],
];

interface Props {
  client: Client;
  user: UserOut;
  onSaved: (user: UserOut) => void;
  onDeleted: () => void;
}

export function SettingsScreen({ client, user, onSaved, onDeleted }: Props) {
  const [name, setName] = useState(user.display_name);
  const [theme, setTheme] = useState<Theme>(asTheme(user.theme));
  const [bank, setBank] = useState(user.bank ?? "");
  const [members, setMembers] = useState<string[]>(user.memberships.map((m) => m.toLowerCase()));
  const [firstOrder, setFirstOrder] = useState(user.first_order);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);

  // Preview the theme while choosing, and go back to the saved one when leaving the page.
  const saved = useRef(user);
  saved.current = user;
  useEffect(() => {
    applyTheme(theme);
  }, [theme]);
  useEffect(() => () => applyTheme(asTheme(saved.current.theme)), []);

  function toggle(member: string) {
    setMembers((current) =>
      current.includes(member) ? current.filter((m) => m !== member) : [...current, member],
    );
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const updated = await client.saveSettings({
        display_name: name.trim(),
        theme,
        bank: bank.trim() === "" ? null : bank.trim(),
        memberships: members,
        first_order: firstOrder,
      });
      onSaved(updated);
      setNote("Changes saved");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  async function remove(event: React.FormEvent) {
    event.preventDefault();
    setRemoving(true);
    setRemoveError(null);
    try {
      await client.deleteAccount({ password: confirm });
      onDeleted();
    } catch (failure) {
      setRemoveError(errorMessage(failure));
      setRemoving(false);
    }
  }

  return (
    <section className="narrow">
      <div className="page-head">
        <h1>Settings</h1>
        <p>
          These are used when your list is priced and when you compare a request: your card, your memberships, and whether
          first-order offers apply.
        </p>
      </div>

      <form onSubmit={save} className="settings">
        <div className="group">
          <div className="field">
            <label htmlFor="name">Your name</label>
            <input
              id="name"
              type="text"
              autoComplete="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <small>Signed in as {user.email}</small>
          </div>
        </div>

        <fieldset className="group">
          <legend>Theme</legend>
          <div className="choices">
            {THEMES.map(([value, label]) => (
              <label key={value} className="choice">
                <input
                  type="radio"
                  name="theme"
                  value={value}
                  checked={theme === value}
                  onChange={() => setTheme(value)}
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="group">
          <div className="field">
            <label htmlFor="bank">Bank</label>
            <input
              id="bank"
              type="text"
              list="banks"
              value={bank}
              onChange={(event) => setBank(event.target.value)}
            />
            <datalist id="banks">
              {BANKS.map((option) => (
                <option key={option} value={option} />
              ))}
            </datalist>
            <small>The card you pay with. Bank offers apply only when it matches.</small>
          </div>
        </div>

        <fieldset className="group">
          <legend>Memberships</legend>
          <div className="choices">
            {MEMBERSHIPS.map((member) => (
              <label key={member} className="choice">
                <input
                  type="checkbox"
                  checked={members.includes(member.toLowerCase())}
                  onChange={() => toggle(member.toLowerCase())}
                />
                {member}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="group">
          <label className="choice">
            <input
              type="checkbox"
              checked={firstOrder}
              onChange={(event) => setFirstOrder(event.target.checked)}
            />
            First-order offers apply (I have not ordered on these apps before)
          </label>
        </div>

        {error && <p role="alert">{error}</p>}
        {note && <p role="status">{note}</p>}
        <button type="submit" disabled={busy}>
          Save changes
        </button>
      </form>

      <form onSubmit={remove} className="group danger-zone">
        <h2>Delete account</h2>
        <p>This removes your account, your list and your history. It cannot be undone.</p>
        <div className="field">
          <label htmlFor="confirm">Confirm with your password</label>
          <input
            id="confirm"
            type="password"
            autoComplete="current-password"
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
        </div>
        {removeError && <p role="alert">{removeError}</p>}
        <button type="submit" className="danger" disabled={confirm === "" || removing}>
          Delete my account
        </button>
      </form>
    </section>
  );
}
