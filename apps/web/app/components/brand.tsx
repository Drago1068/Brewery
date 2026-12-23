"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";

import { apiFetch } from "@/lib/api";
import { DEFAULT_NAME, cachedLogo, cachedName, initials, logoUrl, onBreweryChange, rememberBrewery, type Brewery } from "@/lib/brewery";

/** Header logo and browser-tab title, with the brewery name and logo from Settings. */
export function Brand() {
  const name = useSyncExternalStore(onBreweryChange, cachedName, () => DEFAULT_NAME);
  const logo = useSyncExternalStore(onBreweryChange, cachedLogo, () => "");
  const [broken, setBroken] = useState("");
  const signedOut = (usePathname() ?? "/").startsWith("/login");
  // Signed out, the server won't send the logo; the initials stand in for it.
  const showLogo = logo && logo !== broken && !signedOut;

  useEffect(() => {
    if (signedOut) return;
    apiFetch<Brewery>("/auth/me").then(rememberBrewery).catch(() => undefined); // Offline: keep what this device knows.
  }, [signedOut]);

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
        <span className="brand-name">{name}</span>
      </Link>
    </>
  );
}
