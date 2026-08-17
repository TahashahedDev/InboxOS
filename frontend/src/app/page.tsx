"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { Inbox, Loader2 } from "lucide-react";
import { GoogleIcon } from "@/components/ui/google-icon";
import { MicrosoftIcon } from "@/components/ui/microsoft-icon";
import { useOAuthConnect } from "@/hooks/useOAuthConnect";
import { APIError, auth } from "@/lib/api";
import { cn } from "@/lib/utils";

const FEATURES = [
  "Unified Inbox",
  "Fast Search",
  "AI Ready",
  "Privacy-First",
  "Responsive",
];

function useOutlookConnect() {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const connect = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const { url } = await auth.getOutlookAuthUrl();
      window.location.href = url;
    } catch (err) {
      const message =
        err instanceof APIError && err.status === 503
          ? "Outlook credentials are not configured on this server."
          : "Could not reach Microsoft sign-in. Please try again.";
      setIsLoading(false);
      setError(message);
    }
  }, []);

  return { connect, isLoading, error };
}

export default function LandingPage() {
  const { connect: connectGoogle, isLoading: googleLoading, error: googleError } = useOAuthConnect();
  const { connect: connectOutlook, isLoading: outlookLoading, error: outlookError } = useOutlookConnect();
  const anyLoading = googleLoading || outlookLoading;
  const authError = googleError ?? outlookError;

  return (
    <div className="flex min-h-screen flex-col bg-zinc-950 text-zinc-100">
      {/* Nav */}
      <header className="flex h-14 items-center justify-between border-b border-zinc-900 px-6 md:px-10">
        <Link href="/" className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600">
            <Inbox className="h-3.5 w-3.5 text-white" />
          </div>
          <span className="text-[15px] font-semibold tracking-tight">
            Inbox<span className="text-indigo-400">OS</span>
          </span>
        </Link>
        <Link
          href="/dashboard"
          className="text-sm text-zinc-500 transition-colors hover:text-zinc-200"
        >
          Sign in
        </Link>
      </header>

      {/* Hero */}
      <main className="flex flex-1 flex-col items-center justify-center px-6 py-24 text-center">
        {/* Wordmark */}
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/25">
            <Inbox className="h-6 w-6 text-white" />
          </div>
          <span className="text-3xl font-bold tracking-tight">
            Inbox<span className="text-indigo-400">OS</span>
          </span>
        </div>

        {/* Tagline */}
        <h1 className="max-w-md text-xl font-medium leading-snug tracking-tight text-zinc-100 sm:text-2xl">
          Your Gmail and Outlook in one intelligent inbox.
        </h1>

        {/* Buttons */}
        <div className="mt-10 flex flex-col gap-3 sm:flex-row sm:items-center">
          <button
            type="button"
            onClick={connectGoogle}
            disabled={anyLoading}
            className={cn(
              "inline-flex h-11 items-center justify-center gap-2.5 rounded-xl bg-indigo-600 px-6 text-sm font-semibold text-white shadow-md shadow-indigo-500/20 transition-all hover:bg-indigo-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 focus-visible:ring-offset-zinc-950 disabled:pointer-events-none disabled:opacity-50",
            )}
          >
            {googleLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <GoogleIcon className="h-4 w-4" />
            )}
            Connect Google
          </button>

          <button
            type="button"
            onClick={connectOutlook}
            disabled={anyLoading}
            className="inline-flex h-11 items-center justify-center gap-2.5 rounded-xl border border-zinc-800 bg-zinc-900 px-6 text-sm font-semibold text-zinc-200 transition-all hover:border-zinc-700 hover:bg-zinc-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-600 focus-visible:ring-offset-2 focus-visible:ring-offset-zinc-950 disabled:pointer-events-none disabled:opacity-50"
          >
            {outlookLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <MicrosoftIcon size={16} />
            )}
            Connect Outlook
          </button>
        </div>

        {/* Error */}
        {authError && (
          <p className="mt-4 rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-2.5 text-sm text-red-400">
            {authError}
          </p>
        )}

        {/* Feature list */}
        <div className="mt-14 flex flex-wrap items-center justify-center gap-2">
          {FEATURES.map((f) => (
            <span
              key={f}
              className="rounded-full border border-zinc-800 bg-zinc-900/60 px-3 py-1 text-xs font-medium text-zinc-500"
            >
              {f}
            </span>
          ))}
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-zinc-900 px-6 py-5">
        <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-xs text-zinc-600">
          <a
            href="https://github.com/TahashahedDev/InboxOS"
            target="_blank"
            rel="noopener noreferrer"
            className="transition-colors hover:text-zinc-400"
          >
            GitHub
          </a>
          <span>All Rights Reserved</span>
          <span>© {new Date().getFullYear()} Taha Shahed</span>
        </div>
      </footer>
    </div>
  );
}
