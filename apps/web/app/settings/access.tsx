"use client";

import { useEffect, useState, type FormEvent } from "react";

import { apiFetch } from "@/lib/api";
import { MAX_NAME, MIN_PASSWORD, breweriesChanged, breweryLabel, type BreweryRef, type Me } from "@/lib/brewery";

type Person = { id: string; username: string; display_name: string | null; is_admin: boolean; is_reviewer: boolean; can_sign_off: boolean; is_active: boolean; brewery_ids: string[] };
type Access = { breweries: BreweryRef[]; accounts: Person[] };

/** Breweries kept apart from each other, and the people who can open each one. */
export function BreweriesAndPeople({ me, onSaved }: { me: Me; onSaved: (text: string) => void }) {
  const [access, setAccess] = useState<Access>();
  const [error, setError] = useState("");
  const [adding, setAdding] = useState<"brewery" | "person">();
  const [passwordFor, setPasswordFor] = useState<string>();

  // Asks again when the open brewery is renamed, so the list shows the new name.
  useEffect(() => {
    apiFetch<Access>("/access").then(setAccess).catch((cause: Error) => setError(cause.message));
  }, [me]);

  async function send(done: string, path: string, method: "POST" | "PATCH", body: object) {
    setError("");
    try {
      setAccess(await apiFetch<Access>(`/access${path}`, { method, body: JSON.stringify(body) }));
      setAdding(undefined);
      setPasswordFor(undefined);
      breweriesChanged();
      onSaved(done);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save");
    }
  }

  function addBrewery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void send("Brewery added", "/breweries", "POST", { name: form.get("name"), include_me: form.has("include_me") });
  }

  function addPerson(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const breweries = form.getAll("brewery");
    if (!breweries.length) { setError("Choose at least one brewery for this person."); return; }
    void send("Person added", "/accounts", "POST", {
      display_name: form.get("display_name"), username: form.get("username"), password: form.get("password"), is_reviewer: form.has("is_reviewer"), can_sign_off: form.has("can_sign_off"), brewery_ids: breweries,
    });
  }

  function changePassword(event: FormEvent<HTMLFormElement>, person: Person) {
    event.preventDefault();
    void send("Password saved", `/accounts/${person.id}`, "PATCH", { new_password: new FormData(event.currentTarget).get("password") });
  }

  function toggle(person: Person, brewery: BreweryRef) {
    const has = person.brewery_ids.includes(brewery.id);
    const next = has ? person.brewery_ids.filter((id) => id !== brewery.id) : [...person.brewery_ids, brewery.id];
    if (!next.length) { setError("A person needs at least one brewery. Turn their sign-in off instead."); return; }
    void send("Access saved", `/accounts/${person.id}`, "PATCH", { brewery_ids: next });
  }

  return (
    <section className="card compact-card settings-group" aria-labelledby="access-heading">
      <h2 id="access-heading" className="compact-title">Breweries and people</h2>
      <p className="small muted">Each brewery has its own recipes, inventory, batches, equipment, name and logo. A person sees only the breweries checked for them.</p>

      {access && (
        <>
          <h3 className="access-title">Breweries</h3>
          <ul className="access-list" aria-label="Breweries">
            {access.breweries.map((brewery) => (
              <li key={brewery.id}><strong>{breweryLabel(brewery)}</strong>{brewery.id === me.brewery_id && <span className="muted small">open now</span>}</li>
            ))}
          </ul>
          {adding === "brewery" ? (
            <form className="access-form" onSubmit={addBrewery}>
              <label>Name of the new brewery<input name="name" required maxLength={MAX_NAME} placeholder="Production brewery" /></label>
              <label className="access-check"><input type="checkbox" name="include_me" defaultChecked />I use this brewery too</label>
              <span className="access-actions">
                <button type="submit" className="tool-button primary-tool">Add brewery</button>
                <button type="button" className="tool-button" onClick={() => setAdding(undefined)}>Cancel</button>
              </span>
            </form>
          ) : <span className="access-actions"><button type="button" className="tool-button" onClick={() => setAdding("brewery")}>+ New brewery</button></span>}

          <h3 className="access-title">People</h3>
          <ul className="access-list" aria-label="People">
            {access.accounts.map((person) => {
              const label = person.display_name || person.username;
              const self = person.id === me.id;
              return (
                <li key={person.id}>
                  <span className="access-person"><strong>{label}</strong>
                    <span className="muted small">{person.display_name ? `signs in as ${person.username}` : ""}{self ? " (you)" : ""}{person.is_active ? "" : " (sign-in off)"}</span>
                  </span>
                  <span className="access-checks" role="group" aria-label={`Breweries for ${label}`}>
                    {access.breweries.map((brewery) => (
                      <label key={brewery.id} className="access-check">
                        <input type="checkbox" checked={person.brewery_ids.includes(brewery.id)} disabled={self && brewery.id === me.brewery_id} onChange={() => toggle(person, brewery)} />
                        {breweryLabel(brewery)}
                      </label>
                    ))}
                  </span>
                  {!person.is_admin && (
                    <label className="access-check">
                      <input type="checkbox" checked={person.is_reviewer} onChange={() => void send("Access saved", `/accounts/${person.id}`, "PATCH", { is_reviewer: !person.is_reviewer })} />
                      Review only
                    </label>
                  )}
                  {!person.is_admin && (
                    <label className="access-check">
                      <input type="checkbox" checked={person.can_sign_off} onChange={() => void send("Access saved", `/accounts/${person.id}`, "PATCH", { can_sign_off: !person.can_sign_off })} />
                      Can sign off skills
                    </label>
                  )}
                  {!self && passwordFor !== person.id && (
                    <span className="access-actions">
                      <button type="button" className="tool-button" onClick={() => setPasswordFor(person.id)}>New password</button>
                      <button type="button" className={person.is_active ? "tool-button danger" : "tool-button"} onClick={() => void send(person.is_active ? "Sign-in turned off" : "Sign-in turned on", `/accounts/${person.id}`, "PATCH", { is_active: !person.is_active })}>
                        {person.is_active ? "Turn sign-in off" : "Turn sign-in on"}
                      </button>
                    </span>
                  )}
                  {passwordFor === person.id && (
                    <form className="access-form" onSubmit={(event) => changePassword(event, person)}>
                      <label>New password for {label}<input name="password" type="password" required minLength={MIN_PASSWORD} maxLength={256} autoComplete="new-password" /></label>
                      <span className="access-actions">
                        <button type="submit" className="tool-button primary-tool">Save password</button>
                        <button type="button" className="tool-button" onClick={() => setPasswordFor(undefined)}>Cancel</button>
                      </span>
                    </form>
                  )}
                </li>
              );
            })}
          </ul>
          {adding === "person" ? (
            <form className="access-form" onSubmit={addPerson}>
              <label>Profile name<input name="display_name" maxLength={120} autoComplete="off" /></label>
              <label>Sign-in name<input name="username" required minLength={2} maxLength={120} autoComplete="off" autoCapitalize="none" /></label>
              <label>First password (at least {MIN_PASSWORD} characters)<input name="password" type="password" required minLength={MIN_PASSWORD} maxLength={256} autoComplete="new-password" /></label>
              <span className="access-checks" role="group" aria-label="Breweries for the new person">
                {access.breweries.map((brewery) => (
                  <label key={brewery.id} className="access-check"><input type="checkbox" name="brewery" value={brewery.id} />{breweryLabel(brewery)}</label>
                ))}
              </span>
              <label className="access-check"><input type="checkbox" name="is_reviewer" />Review only: can look at everything and comment, but not change anything</label>
              <label className="access-check"><input type="checkbox" name="can_sign_off" />Can sign off skills: confirms in the Academy that someone else has shown a skill</label>
              <p className="small muted">They can change the password themselves under Settings &gt; Profile.</p>
              <span className="access-actions">
                <button type="submit" className="tool-button primary-tool">Add person</button>
                <button type="button" className="tool-button" onClick={() => setAdding(undefined)}>Cancel</button>
              </span>
            </form>
          ) : <span className="access-actions"><button type="button" className="tool-button" onClick={() => setAdding("person")}>+ New person</button></span>}
        </>
      )}
      {error && <div className="alert error" role="alert">{error}</div>}
    </section>
  );
}
