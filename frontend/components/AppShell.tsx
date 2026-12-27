"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Loader2, LogOut, Settings, User } from "lucide-react";
import { AuthProvider, useAuth } from "@/components/AuthProvider";
import { AuthScreen } from "@/components/AuthScreen";
import { ChatProvider } from "@/components/ChatProvider";

function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const { user, loading, signOut } = useAuth();
  const pathname = usePathname();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="inline-flex items-center gap-2.5 text-sm font-medium text-slate-600">
          <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
          Loading KNOWVIA AI...
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen />;
  }

  const onSettings = pathname.startsWith("/settings");

  return (
    <ChatProvider userId={user.id}>
      <div className="flex min-h-screen flex-col bg-slate-50">
        {/* Clean Minimal Header */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-navy-900 text-white shadow-sm">
          <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
            <Link href="/" className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600/20 ring-1 ring-brand-400/30">
                <img
                  src="/knowvia-logo.svg"
                  alt="KNOWVIA AI logo"
                  className="h-6 w-6"
                />
              </div>
              <div className="min-w-0 leading-tight">
                <div className="truncate text-sm font-semibold tracking-wide text-white">
                  KNOWVIA AI
                </div>
                <div className="hidden truncate text-[10px] text-navy-300 sm:block">
                  Turn Documents into Intelligence.
                </div>
              </div>
            </Link>

            <div className="flex items-center gap-2 sm:gap-3">
              {/* Logged-in Profile Badge */}
              <div className="inline-flex max-w-[160px] items-center gap-1.5 rounded-full bg-navy-800 px-3 py-1 text-xs font-medium text-navy-100 ring-1 ring-navy-700 sm:max-w-[220px]">
                <User className="h-3.5 w-3.5 shrink-0 text-brand-300" />
                <span className="truncate">{user.name}</span>
              </div>

              {/* Minimal Settings / Back link */}
              <Link
                href={onSettings ? "/" : "/settings"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-2.5 py-1.5 text-xs font-medium text-navy-100 transition-colors hover:bg-navy-700 hover:text-white"
                title={onSettings ? "Back to Workspace" : "System Status"}
              >
                <Settings className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">
                  {onSettings ? "Workspace" : "Status"}
                </span>
              </Link>

              {/* Sign Out */}
              <button
                type="button"
                onClick={() => void signOut()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-800 px-2.5 py-1.5 text-xs font-medium text-navy-100 transition-colors hover:border-rose-400/50 hover:bg-rose-600/90 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-4 sm:px-6 sm:py-5">
          {children}
        </main>
      </div>
    </ChatProvider>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <WorkspaceShell>{children}</WorkspaceShell>
    </AuthProvider>
  );
}
