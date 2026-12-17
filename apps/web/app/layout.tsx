import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { THEME_BOOT_SCRIPT } from "@/lib/settings";

import { AppNav } from "./components/app-nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Brewing Platform",
  description: "Measured brewing, repeatable results.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f4f0" },
    { media: "(prefers-color-scheme: dark)", color: "#14110f" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body>
        <header className="site-header">
          <Link className="brand" href="/" aria-label="Brewing Platform home">
            <span className="brand-mark" aria-hidden="true">BP</span>
            <span>Brewing Platform</span>
          </Link>
          <AppNav placement="top" />
        </header>
        <main>{children}</main>
        <AppNav placement="bottom" />
      </body>
    </html>
  );
}
