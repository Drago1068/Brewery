"use client";

import { useState, type FormEvent } from "react";

import { apiFetch } from "@/lib/api";
import { MIN_PASSWORD, type Me } from "@/lib/brewery";

type Props = { me: Me; onChange: (me: Me) => void; onSaved: (text: string) => void };

/** Profile name, sign-in name and password of the person signed in. */
export function ProfileFields({ me, onChange, onSaved }: Props) {
  const [name, setName] = useState(me.display_name ?? "");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");

  async function send(done: string, request: () => Promise<Me>) {
    setError("");
    try {
      onChange(await request());
      onSaved(done);
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save");
      return false;
    }
  }

  function saveName(event: FormEvent) {
    event.preventDefault();
    void send("Profile name saved", () => apiFetch<Me>("/auth/me", { method: "PATCH", body: JSON.stringify({ display_name: name }) }));
  }

  async function saveSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      username: form.get("username"),
      new_password: form.get("new_password") || undefined,
      current_password: form.get("current_password"),
    };
    if (await send("Sign-in saved", () => apiFetch<Me>("/auth/me/sign-in", { method: "POST", body: JSON.stringify(body) }))) setEditing(false);
  }

  return (
    <>
      <form className="setting-row" onSubmit={saveName}>
        <label htmlFor="profile-name">Profile name</label>
        <span className="brewery-name-field">
          <input id="profile-name" className="short-input" value={name} maxLength={120} placeholder={me.username} autoComplete="name" onChange={(event) => setName(event.target.value)} />
          <button type="submit" className="tool-button" aria-label="Save profile name">Save</button>
        </span>
      </form>
      <div className="setting-row">
        <span>Sign-in name</span>
        <span className="brewery-name-field">
          <strong>{me.username}</strong>
          {!editing && <button type="button" className="tool-button" onClick={() => setEditing(true)}>Change sign-in name or password</button>}
        </span>
      </div>
      {editing && (
        <form className="access-form" onSubmit={saveSignIn}>
          <label>Sign-in name<input name="username" defaultValue={me.username} required minLength={2} maxLength={120} autoComplete="username" autoCapitalize="none" /></label>
          <label>New password (leave empty to keep it)<input name="new_password" type="password" minLength={MIN_PASSWORD} maxLength={256} autoComplete="new-password" /></label>
          <label>Current password<input name="current_password" type="password" required maxLength={256} autoComplete="current-password" /></label>
          <span className="access-actions">
            <button type="submit" className="tool-button primary-tool">Save sign-in</button>
            <button type="button" className="tool-button" onClick={() => { setEditing(false); setError(""); }}>Cancel</button>
          </span>
          <p className="small muted">A new password has at least {MIN_PASSWORD} characters and signs out your other devices.</p>
        </form>
      )}
      {error && <div className="alert error" role="alert">{error}</div>}
    </>
  );
}
