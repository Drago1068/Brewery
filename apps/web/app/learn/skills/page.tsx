"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { apiFetch } from "@/lib/api";
import { anyOf, skillsHref, type Skill, type SkillsPage } from "@/lib/academy";

import { useAcademy } from "../use-academy";

export default function SkillsRoute() {
  return <Suspense><Skills /></Suspense>;
}

function Skills() {
  const router = useRouter();
  const personId = useSearchParams().get("person");
  const { data, error, reload } = useAcademy<SkillsPage>(`/academy/skills${personId ? `?account_id=${encodeURIComponent(personId)}` : ""}`);

  // The link from a module on the Academy page opens at that module.
  const loaded = data !== undefined;
  useEffect(() => {
    if (loaded && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [loaded]);

  if (!data) return <div className="page-shell compact-page learn-page">{error ? <><div className="alert error" role="alert">{error}</div><Link href="/learn">Back to the Academy</Link></> : <p className="muted">Loading skills…</p>}</div>;
  const all = data.modules.flatMap((module) => module.skills);
  const shown = all.filter((skill) => skill.sign_off).length;
  return (
    <div className="page-shell compact-page learn-page">
      <p className="small"><Link href="/learn">Academy</Link></p>
      <div className="list-head">
        <h1>Practical skills <InfoTip topic="skills" label="practical skills" /></h1>
        {data.people.length > 1 && (
          <label className="skill-person">Whose skills
            <select value={data.person.id} onChange={(event) => router.replace(skillsHref(event.target.value))}>
              {data.people.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
            </select>
          </label>
        )}
      </div>
      <p><strong>{data.is_me ? "You have" : `${data.person.name} has`} {shown} of {all.length} signed off.</strong>{" "}
        {data.can_sign
          ? "Watch them do it, check each point, then sign."
          : data.signers.length > 0
            ? `Ask ${anyOf(data.signers)} to watch you and sign.`
            : "Nobody else here can sign off your skills yet. The Admin can choose someone under Settings > Breweries and people."}
      </p>
      {data.modules.map((module) => (
        <section key={module.id} id={module.id} className="card compact-card module-card" aria-label={module.title}>
          <div className="list-head">
            <h2 className="compact-title">{module.title}{module.audience === "pro" ? <span className="muted"> · commercial brewing</span> : ""}</h2>
            <span className="muted small">{module.skills.filter((skill) => skill.sign_off).length}/{module.skills.length}</span>
          </div>
          <ul className="skill-list">
            {module.skills.map((skill) => <SkillRow key={`${data.person.id}:${skill.id}`} skill={skill} person={data.person} canSign={data.can_sign} onSaved={reload} />)}
          </ul>
        </section>
      ))}
    </div>
  );
}

function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

const day = (value: string) => new Date(`${value}T12:00`).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

function SkillRow({ skill, person, canSign, onSaved }: { skill: Skill; person: SkillsPage["person"]; canSign: boolean; onSaved: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const signed = skill.sign_off;

  async function save(path: string, init: RequestInit) {
    setBusy(true); setError("");
    try {
      await apiFetch(path, init);
      setAsking(false);
      await onSaved();
    } catch (reason) {
      setError((reason as Error).message);
    }
    setBusy(false);
  }

  function sign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void save("/academy/sign-offs", {
      method: "POST",
      body: JSON.stringify({ account_id: person.id, skill_id: skill.id, shown_on: form.get("shown_on"), note: form.get("note") }),
    });
  }

  return (
    <li>
      <details>
        <summary><strong>{skill.title}</strong><span className={signed ? "lesson-status" : "lesson-status open"}>{signed ? "✓ Signed off" : "Not yet"}</span></summary>
        <ul className="look-for" aria-label="What to look for">{skill.look_for.map((line) => <li key={line}>{line}</li>)}</ul>
        {signed && <p className="muted">Shown on {day(signed.shown_on)}, signed by {signed.signed_by}.{signed.note && <> “{signed.note}”</>}</p>}
        {!signed && canSign && !asking && <button type="button" className="tool-button primary-tool" onClick={() => setAsking(true)}>Sign off</button>}
        {!signed && canSign && asking && (
          <form className="access-form" onSubmit={sign}>
            <label>Day they showed it<input name="shown_on" type="date" required defaultValue={today()} max={today()} /></label>
            <label>Note (optional)<input name="note" maxLength={500} placeholder="What went well, or what to work on" /></label>
            <span className="access-actions">
              <button type="submit" className="tool-button primary-tool" disabled={busy}>{busy ? "Signing…" : `I saw ${person.name} do this`}</button>
              <button type="button" className="tool-button" disabled={busy} onClick={() => setAsking(false)}>Cancel</button>
            </span>
          </form>
        )}
        {signed?.can_withdraw && (asking
          ? <span className="access-actions">
              <button type="button" className="tool-button danger" disabled={busy} onClick={() => void save(`/academy/sign-offs/${signed.id}`, { method: "DELETE" })}>Withdraw this sign-off</button>
              <button type="button" className="tool-button" disabled={busy} onClick={() => setAsking(false)}>Keep it</button>
            </span>
          : <button type="button" className="tool-button" onClick={() => setAsking(true)}>Withdraw</button>)}
        {error && <p className="field-error" role="alert">{error}</p>}
      </details>
    </li>
  );
}
