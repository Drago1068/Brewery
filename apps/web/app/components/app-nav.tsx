"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

type Item = { href: string; label: string; short: string; match: (path: string) => boolean; icon: React.ReactNode };

const svg = (path: React.ReactNode) => (
  <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{path}</svg>
);

const BREW_DAY = /^\/batches\/[^/]+\/brew-day/;

/** Main menu: top bar on desktop/tablet, bottom tab bar on phones (Brewfather's mobile pattern). */
export const NAV_ITEMS: Item[] = [
  {
    href: "/", label: "Recipe Design", short: "Recipes",
    match: (p) => p === "/" || p.startsWith("/recipes") || p.startsWith("/designer"),
    icon: svg(<><path d="M5 4h11l3 3v13H5z" /><path d="M9 10h7M9 14h7M9 18h4" /></>),
  },
  {
    href: "/brews", label: "Active Brews", short: "Brews",
    match: (p) => p.startsWith("/brews") || p.startsWith("/brew/") || BREW_DAY.test(p),
    icon: svg(<><path d="M7 3h8v3l3 4v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-9l3-4z" /><path d="M4 13h14" /></>),
  },
  {
    href: "/fermentation", label: "Fermentation", short: "Ferment",
    match: (p) => p.startsWith("/ferment"),
    icon: svg(<><path d="M7 3h10M8 3v9l4 6 4-6V3" /><path d="M12 18v3M8 9h8" /></>),
  },
  {
    href: "/batches", label: "Batches", short: "Batches",
    match: (p) => ((p === "/batches" || p.startsWith("/batches/")) && !BREW_DAY.test(p)) || p === "/qa" || p.startsWith("/qa/") || p.startsWith("/experiments"),
    icon: svg(<><path d="M6 3h12l-1.5 17a1.5 1.5 0 0 1-1.5 1.4H9a1.5 1.5 0 0 1-1.5-1.4z" /><path d="M6.6 9h10.8" /><path d="M12 13.5l.9 1.8 2 .3-1.45 1.4.35 2-1.8-.95-1.8.95.35-2-1.45-1.4 2-.3z" /></>),
  },
  {
    href: "/stock", label: "Inventory", short: "Inventory",
    match: (p) => p.startsWith("/stock"),
    icon: svg(<><path d="M3 8l9-5 9 5v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" /><path d="M8 20v-7h8v7M8 16h8" /></>),
  },
  {
    href: "/learn", label: "Academy", short: "Academy",
    match: (p) => p.startsWith("/learn"),
    icon: svg(<><path d="M2 9l10-5 10 5-10 5z" /><path d="M6 11v5c3 2 9 2 12 0v-5" /></>),
  },
  {
    href: "/settings", label: "Settings", short: "Settings",
    match: (p) => p.startsWith("/settings") || p.startsWith("/equipment"),
    icon: svg(<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>),
  },
];

/** placement "top" sits in the header; "bottom" is rendered outside it, because the header's
 * backdrop blur would otherwise pin a fixed bar to the header instead of the screen. */
export function AppNav({ placement }: { placement: "top" | "bottom" }) {
  const path = usePathname() ?? "/";
  if (path.startsWith("/login")) return null;
  // The brew-day checklist has its own fixed timer bar at the bottom; keep the screen for it.
  if (placement === "bottom" && BREW_DAY.test(path)) return null;
  return (
    <nav className={placement === "top" ? "top-nav" : "bottom-nav"} aria-label={placement === "top" ? "Main menu" : "Main menu (phone)"}>
      {NAV_ITEMS.map((item) => (
        <Link key={item.href} href={item.href} className={item.match(path) ? "active" : ""} aria-current={item.match(path) ? "page" : undefined}>
          {item.icon}<span>{placement === "top" ? item.label : item.short}</span>
        </Link>
      ))}
    </nav>
  );
}
