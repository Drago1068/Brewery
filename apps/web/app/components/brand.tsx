"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";

import { apiFetch, noteOpenBrewery } from "@/lib/api";
import { DEFAULT_NAME, breweryLabel, cachedLogo, cachedName, initials, logoUrl, onBreweriesChange, onBreweryChange, openBrewery, rememberBrewery, type Me } from "@/lib/brewery";

/** Header logo and browser-tab title, with the brewery name and logo from Settings. With more
 * than one brewery, the name becomes a menu that opens the others. */
export function Brand() {
  const name = useSyncExternalStore(onBreweryChange, cachedName, () => DEFAULT_NAME);
  const logo = useSyncExternalStore(onBreweryChange, cachedLogo, () => "");
  const [broken, setBroken] = useState("");
  const [me, setMe] = useState<Me>();
  const [switching, setSwitching] = useState(false);
  const [failed, setFailed] = useState(false);
  const signedOut = (usePathname() ?? "/").startsWith("/login");
  // Signed out, the server won't send the logo; the initials stand in for it.
  const showLogo = logo && logo !== broken && !signedOut;

  useEffect(() => {
    if (signedOut) return;
    const load = () => apiFetch<Me>("/auth/me")
      .then((next) => { noteOpenBrewery(next.brewery_id); rememberBrewery(next); setMe(next); })
      .catch(() => undefined); // Offline: keep what this device knows.
    void load();
    return onBreweriesChange(load);
  }, [signedOut]);

  async function open(id: string) {
    setSwitching(true);
    setFailed(false);
    try {
      await openBrewery(id);
    } catch {
      setFailed(true);
      setSwitching(false); // The menu goes back to the brewery that is still open.
    }
  }

  const choices = !signedOut && me && me.breweries.length > 1 ? me.breweries : null;

  return (
    <>
      <title>{name}</title>
      {showLogo && <link rel="icon" href={logoUrl(logo)} />}
      <Link className="brand" href="/" aria-label={`${name} home`}>
        {showLogo ? (
          // eslint-disable-next-line @next/next/no-img-element -- already small, and behind sign-in
          <img className="brand-logo" src={logoUrl(logo)} alt="" onError={() => setBroken(logo)} />
        ) : (
          <span className="brand-mark" aria-hidden="true">{initials(name)}</span>
        )}
        {!choices && <span className="brand-name">{name}</span>}
      </Link>
      {choices && (
        <select className="brewery-switch" aria-label="Open brewery" value={me?.brewery_id} disabled={switching} onChange={(event) => void open(event.target.value)}>
          {choices.map((brewery) => (
            <option key={brewery.id} value={brewery.id}>{breweryLabel(brewery)}</option>
          ))}
        </select>
      )}
      {failed && <span className="small muted" role="alert">Could not switch. Try again.</span>}
    </>
  );
}
