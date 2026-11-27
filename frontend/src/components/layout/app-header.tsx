import Link from "next/link";

import { UserMenu } from "@/components/layout/user-menu";

export function AppHeader() {
  return (
    <header className="border-b border-border/80 bg-white/80 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/dashboard" className="flex items-center gap-2">
            <span className="flex size-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-semibold text-white">
              S
            </span>
            <span className="text-base font-semibold tracking-tight text-slate-900">
              SumitRag
            </span>
          </Link>
          <nav className="hidden items-center gap-4 text-sm sm:flex">
            <Link
              href="/dashboard"
              className="text-slate-600 transition-colors hover:text-indigo-700"
            >
              Dashboard
            </Link>
            <Link
              href="/dashboard/chat"
              className="text-slate-600 transition-colors hover:text-indigo-700"
            >
              Chat
            </Link>
          </nav>
        </div>
        <UserMenu />
      </div>
    </header>
  );
}
