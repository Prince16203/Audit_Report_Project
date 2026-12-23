import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import UserSwitcher from "@/components/UserSwitcher";
import "./globals.css";

export const metadata: Metadata = {
  title: "Audit Report Platform",
  description: "Environment and Health & Safety audits with live scoring",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
            <nav className="flex items-center gap-6 text-sm font-medium">
              <Link href="/" className="text-base font-semibold text-slate-900">
                Audit Platform
              </Link>
              <Link href="/env" className="text-slate-600 hover:text-slate-900">
                Environment
              </Link>
              <Link href="/hs" className="text-slate-600 hover:text-slate-900">
                Health &amp; Safety
              </Link>
            </nav>
            <UserSwitcher />
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">
          <Suspense fallback={<p className="text-slate-500">Loading…</p>}>{children}</Suspense>
        </main>
      </body>
    </html>
  );
}