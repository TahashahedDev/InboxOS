"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Button } from "@/components/ui/button";
import { AlertCircle, ArrowLeft } from "lucide-react";

const ERROR_MESSAGES: Record<string, string> = {
  // Google errors
  access_denied:
    "Access was denied. If you clicked Cancel, just try again. " +
    "If you didn't cancel, the app may still be in testing mode — contact the owner to be added as a test user.",
  missing_state: "The authentication request was tampered with or expired. Please start over.",
  state_mismatch: "Security check failed. Please try connecting again.",
  token_exchange_failed: "We couldn't complete the sign-in. Please try again.",
  userinfo_failed: "We couldn't retrieve your profile. Please try again.",
  db_error: "A database error occurred while saving your account. Please try again.",
  internal_error: "An unexpected error occurred. Please try again.",
  oauth_not_configured:
    "Google OAuth credentials are not configured on this server. " +
    "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env and restart.",
  // Microsoft / Outlook errors
  outlook_not_configured:
    "Microsoft OAuth credentials are not configured on this server. " +
    "Add OUTLOOK_CLIENT_ID and OUTLOOK_CLIENT_SECRET to backend/.env and restart.",
  token_exchange_failed_outlook: "We couldn't complete the Microsoft sign-in. Please try again.",
  consent_required:
    "Additional permissions are required. Please sign in again and accept the requested permissions.",
  interaction_required:
    "Microsoft requires you to sign in interactively. Please try connecting again.",
  invalid_grant: "Your Microsoft session has expired. Please sign in again.",
};

function ErrorContent() {
  const params = useSearchParams();
  const reason = params.get("reason") ?? "unknown";
  const message = ERROR_MESSAGES[reason] ?? "Something went wrong during sign-in. Please try again.";

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-zinc-950 px-4">
      <div className="w-full max-w-md text-center">
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-2xl border border-red-500/30 bg-red-500/10">
          <AlertCircle className="h-8 w-8 text-red-400" />
        </div>
        <h1 className="text-2xl font-bold text-white">Sign-in failed</h1>
        <p className="mt-3 text-zinc-400">{message}</p>

        <Button
          variant="gradient"
          size="lg"
          className="mt-8 w-full"
          onClick={() => (window.location.href = "/")}
        >
          <ArrowLeft className="h-4 w-4" />
          Back to home
        </Button>
      </div>
    </div>
  );
}

export default function AuthErrorPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-zinc-950" />}>
      <ErrorContent />
    </Suspense>
  );
}
