import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { THEME_BOOT_SCRIPT } from "@/lib/settings";

import { AppNav } from "./components/app-nav";
import { Brand } from "./components/brand";
import { Comments } from "./components/comments";
import "./globals.css";

export const metadata: Metadata = {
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
          <Brand />
          <AppNav placement="top" />
          <Comments />
        </header>
        <main>{children}</main>
        <AppNav placement="bottom" />
      </body>
    </html>
  );
}
