import type { Metadata } from "next";
import "./globals.css";
import { Nav } from "@/components/nav";

export const metadata: Metadata = {
  title: { default: "Sponsorship Job Platform", template: "%s - Sponsorship Jobs" },
  description: "Local-first UK visa-sponsorship job workflow",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:rounded-lg focus:bg-card focus:px-3 focus:py-2">
          Skip to content
        </a>
        <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-4 px-4 py-6 md:flex-row md:gap-8 md:px-6 md:py-8">
          <aside className="shrink-0 md:sticky md:top-8 md:h-fit md:w-52">
            <p className="mb-3 px-3 text-sm font-semibold tracking-tight md:mb-6">Sponsorship Jobs</p>
            <Nav />
          </aside>
          <main id="main" className="min-w-0 flex-1">{children}</main>
        </div>
      </body>
    </html>
  );
}
